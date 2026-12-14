"""Web Research Skill: resilient web search, clean extraction, and source tier grading."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import socket
from dataclasses import dataclass
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import httpx
from bs4 import BeautifulSoup

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
}

TIER_1_DOMAINS = (
    ".gov",
    ".gov.hk",
    "hkma.gov.hk",
    "sfc.hk",
    "hkex.com.hk",
    "hkexnews.hk",
    "sec.gov",
    "finra.org",
    "bis.org",
    "imf.org",
    "worldbank.org",
    "europa.eu",
    "arxiv.org",
    "cyberport.hk",
)

TIER_2_DOMAINS = (
    "reuters.com",
    "bloomberg.com",
    "ft.com",
    "wsj.com",
    "cnbc.com",
    "scmp.com",
    "economist.com",
    "coindesk.com",
    "theblock.co",
    "github.com",
    "wikipedia.org",
)


@dataclass
class PageContent:
    url: str
    title: str
    text: str
    error: str | None = None


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str


def evaluate_source_tier(url: str) -> str:
    """Classify a source URL into Tier 1 (Official), Tier 2 (Authoritative), or Tier 3."""
    lower = url.lower()
    if any(token in lower for token in TIER_1_DOMAINS):
        return "Tier 1 (Official/Primary)"
    if any(token in lower for token in TIER_2_DOMAINS):
        return "Tier 2 (Authoritative)"
    return "Tier 3 (Secondary/Web)"


def _clean_html(html: str, max_chars: int = 8000) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.string.strip() if soup.title and soup.title.string else "Untitled"

    for tag in soup(["script", "style", "noscript", "svg", "header", "footer", "nav", "aside"]):
        tag.decompose()

    lines = [line.strip() for line in soup.get_text(separator="\n").splitlines()]
    text = "\n".join(line for line in lines if line)
    if len(text) > max_chars:
        text = text[:max_chars] + "\n...[truncated]"
    return title, text


_BLOCKED_NETWORKS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
)


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return any(ip in net for net in _BLOCKED_NETWORKS) or ip.is_multicast


def is_safe_public_url(url: str) -> tuple[bool, str | None]:
    """Reject non-HTTP(S) schemes and local/private/link-local IP targets to prevent SSRF."""
    try:
        parsed = urlparse(url)
    except Exception:
        return False, "Invalid URL"
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False, "Only public http/https URLs are permitted"
    host = parsed.hostname.lower()
    if host in ("localhost", "0.0.0.0") or host.endswith(".local") or host.endswith(".internal"):
        return False, f"Blocked restricted hostname: {host}"
    try:
        ip = ipaddress.ip_address(host)
        if _is_blocked_ip(ip):
            return False, f"Blocked non-public IP address: {host}"
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
            for info in infos:
                resolved_ip = ipaddress.ip_address(info[4][0])
                if _is_blocked_ip(resolved_ip):
                    return False, f"Blocked hostname resolving to non-public IP: {host}"
        except socket.gaierror:
            pass
    return True, None


async def fetch_page(url: str, timeout: float = 15.0, max_chars: int = 8000) -> PageContent:
    """Fetch a single public web page or JSON endpoint and extract clean readable text."""
    safe, reason = is_safe_public_url(url)
    if not safe:
        return PageContent(url=url, title="", text="", error=reason or "Blocked URL")
    try:
        async with httpx.AsyncClient(
            headers=DEFAULT_HEADERS, follow_redirects=True, timeout=timeout
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            content_type = resp.headers.get("content-type", "").lower()

            if "application/pdf" in content_type or url.lower().endswith(".pdf"):
                return PageContent(
                    url=str(resp.url),
                    title=urlparse(str(resp.url)).path.rsplit("/", 1)[-1] or "PDF Document",
                    text="[PDF document detected; direct HTML text extraction skipped.]",
                )

            if "application/json" in content_type:
                try:
                    pretty = json.dumps(resp.json(), ensure_ascii=False, indent=2)
                except Exception:
                    pretty = resp.text
                return PageContent(
                    url=str(resp.url),
                    title=urlparse(str(resp.url)).netloc or "JSON Endpoint",
                    text=pretty[:max_chars],
                )

            title, text = _clean_html(resp.text, max_chars=max_chars)
            return PageContent(url=str(resp.url), title=title, text=text)
    except Exception as exc:
        return PageContent(url=url, title="", text="", error=str(exc))


async def fetch_pages(urls: list[str], max_chars: int = 6000) -> list[PageContent]:
    """Fetch multiple URLs concurrently."""
    return await asyncio.gather(*(fetch_page(u, max_chars=max_chars) for u in urls))


def _unwrap_ddg_url(raw_href: str) -> str:
    if "duckduckgo.com/l/?" in raw_href:
        parsed = urlparse(raw_href)
        uddg = parse_qs(parsed.query).get("uddg")
        if uddg:
            return unquote(uddg[0])
    return raw_href


async def search_web_ddg(query: str, max_results: int = 5) -> list[SearchResult]:
    """Search DuckDuckGo HTML endpoint for relevant public web pages."""
    results: list[SearchResult] = []
    try:
        async with httpx.AsyncClient(
            headers=DEFAULT_HEADERS, follow_redirects=True, timeout=12.0
        ) as client:
            resp = await client.post("https://html.duckduckgo.com/html/", data={"q": query})
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            for item in soup.select(".result")[:max_results]:
                link = item.select_one(".result__a")
                snippet_el = item.select_one(".result__snippet")
                if not link:
                    continue
                href = _unwrap_ddg_url(str(link.get("href", "")))
                if not href.startswith("http"):
                    continue
                results.append(
                    SearchResult(
                        title=link.get_text(strip=True),
                        url=href,
                        snippet=snippet_el.get_text(strip=True) if snippet_el else "",
                    )
                )
    except Exception:
        return results
    return results


async def _search_ddg_lite(query: str, max_results: int = 5) -> list[SearchResult]:
    results: list[SearchResult] = []
    try:
        async with httpx.AsyncClient(
            headers=DEFAULT_HEADERS, follow_redirects=True, timeout=12.0
        ) as client:
            resp = await client.post("https://lite.duckduckgo.com/lite/", data={"q": query})
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            for link in soup.select("a.result-link")[:max_results]:
                href = _unwrap_ddg_url(str(link.get("href", "")))
                if not href.startswith("http"):
                    continue
                results.append(
                    SearchResult(title=link.get_text(strip=True), url=href, snippet="")
                )
    except Exception:
        return results
    return results


async def _search_wikipedia(query: str, max_results: int = 3) -> list[SearchResult]:
    results: list[SearchResult] = []
    try:
        api_url = (
            "https://en.wikipedia.org/w/api.php"
            f"?action=opensearch&search={quote_plus(query)}&limit={max_results}&format=json"
        )
        async with httpx.AsyncClient(headers=DEFAULT_HEADERS, timeout=10.0) as client:
            resp = await client.get(api_url)
            resp.raise_for_status()
            payload = resp.json()
            titles = payload[1] if len(payload) > 1 else []
            snippets = payload[2] if len(payload) > 2 else []
            urls = payload[3] if len(payload) > 3 else []
            for idx, url in enumerate(urls):
                if isinstance(url, str) and url.startswith("http"):
                    results.append(
                        SearchResult(
                            title=str(titles[idx]) if idx < len(titles) else url,
                            url=url,
                            snippet=str(snippets[idx]) if idx < len(snippets) else "",
                        )
                    )
    except Exception:
        return results
    return results


async def search_web_resilient(query: str, max_results: int = 5) -> list[SearchResult]:
    """Search with primary DuckDuckGo HTML, then Lite and Wikipedia fallbacks."""
    hits = await search_web_ddg(query, max_results=max_results)
    if hits:
        return hits
    hits = await _search_ddg_lite(query, max_results=max_results)
    if hits:
        return hits
    return await _search_wikipedia(query, max_results=min(max_results, 3))
