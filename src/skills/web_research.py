"""Web Research Skill: resilient web search, clean extraction, and source tier grading."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import socket
import re
import xml.etree.ElementTree as ET
from itertools import zip_longest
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
    "mpfa.org.hk",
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


MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MiB cap to prevent OOM on large/malicious payloads

_BLOCKED_NETWORKS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("::/128"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
)


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return _is_blocked_ip(ip.ipv4_mapped)
    return (
        any(ip in net for net in _BLOCKED_NETWORKS)
        or ip.is_multicast
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_unspecified
    )


def evaluate_source_tier(url: str) -> str:
    """Classify a source URL into Tier 1 (Official), Tier 2 (Authoritative), or Tier 3."""
    try:
        host = (urlparse(url).hostname or "").lower().rstrip(".")
    except Exception:
        return "Tier 3 (Secondary/Web)"
    if not host:
        return "Tier 3 (Secondary/Web)"

    def _matches_domain(domain: str) -> bool:
        d = domain.lstrip(".").lower()
        return host == d or host.endswith("." + d)

    if any(_matches_domain(d) for d in TIER_1_DOMAINS) or host.endswith((".gov", ".gov.hk", ".gov.uk", ".gov.sg", ".gov.cn")):
        return "Tier 1 (Official/Primary)"
    if any(_matches_domain(d) for d in TIER_2_DOMAINS):
        return "Tier 2 (Authoritative)"
    return "Tier 3 (Secondary/Web)"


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


def is_news_redirect(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.hostname == "news.google.com" and parsed.path.startswith(("/rss/articles/", "/articles/", "/read/"))


async def _check_request(request: httpx.Request) -> None:
    safe, reason = await asyncio.to_thread(is_safe_public_url, str(request.url))
    if not safe:
        raise ValueError(reason)


async def fetch_page(url: str, timeout: float = 15.0, max_chars: int = 8000) -> PageContent:
    """Fetch a single public web page or JSON endpoint and extract clean readable text."""
    safe, reason = await asyncio.to_thread(is_safe_public_url, url)
    if not safe:
        return PageContent(url=url, title="", text="", error=reason or "Blocked URL")
    if is_news_redirect(url):
        return PageContent(url, "", "", "Google News redirect")
    try:
        async with httpx.AsyncClient(
            event_hooks={"request": [_check_request]},
            headers=DEFAULT_HEADERS, follow_redirects=True, timeout=timeout
        ) as client:
            async with client.stream("GET", url) as resp:
                resp.raise_for_status()
                final_url = str(resp.url)
                content_type = resp.headers.get("content-type", "").lower()

                if "application/pdf" in content_type or final_url.lower().endswith(".pdf"):
                    return PageContent(
                        url=final_url,
                        title=urlparse(final_url).path.rsplit("/", 1)[-1] or "PDF Document",
                        text="[PDF document detected; direct HTML text extraction skipped.]",
                    )

                content_length = resp.headers.get("content-length")
                if content_length and content_length.isdigit() and int(content_length) > MAX_RESPONSE_BYTES:
                    return PageContent(
                        url=final_url,
                        title="",
                        text="",
                        error=f"Response too large ({content_length} bytes exceeds {MAX_RESPONSE_BYTES} byte limit)",
                    )

                chunks: list[bytes] = []
                total = 0
                async for chunk in resp.aiter_bytes():
                    total += len(chunk)
                    if total > MAX_RESPONSE_BYTES:
                        chunks.append(chunk[: max(0, MAX_RESPONSE_BYTES - (total - len(chunk)))])
                        break
                    chunks.append(chunk)
                raw_bytes = b"".join(chunks)
                encoding = resp.encoding or "utf-8"
                body_text = raw_bytes.decode(encoding, errors="replace")

                if "application/json" in content_type:
                    try:
                        pretty = json.dumps(json.loads(body_text), ensure_ascii=False, indent=2)
                    except Exception:
                        pretty = body_text
                    return PageContent(
                        url=final_url,
                        title=urlparse(final_url).netloc or "JSON Endpoint",
                        text=pretty[:max_chars],
                    )

                title, text = _clean_html(body_text, max_chars=max_chars)
                return PageContent(url=final_url, title=title, text=text)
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
            event_hooks={"request": [_check_request]},
            headers=DEFAULT_HEADERS, follow_redirects=True, timeout=12.0
        ) as client:
            resp = await client.post("https://html.duckduckgo.com/html/", data={"q": query})
            if resp.status_code != 200:
                return []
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
            event_hooks={"request": [_check_request]},
            headers=DEFAULT_HEADERS, follow_redirects=True, timeout=12.0
        ) as client:
            resp = await client.post("https://lite.duckduckgo.com/lite/", data={"q": query})
            if resp.status_code != 200:
                return []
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


async def _search_bing_rss(query: str, max_results: int = 5) -> list[SearchResult]:
    """Search Bing RSS feed for direct web URLs without JS challenges."""
    results: list[SearchResult] = []
    try:
        has_cjk = any("\u4e00" <= ch <= "\u9fff" for ch in query)
        mkt = "zh-HK" if has_cjk else "en-HK"
        url = f"https://www.bing.com/search?q={quote_plus(query)}&format=rss&mkt={mkt}"
        async with httpx.AsyncClient(
            event_hooks={"request": [_check_request]},
            headers=DEFAULT_HEADERS, follow_redirects=True, timeout=12.0
        ) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                return results
            root = ET.fromstring(resp.text)
            for item in root.findall(".//item")[:max_results]:
                link = (item.findtext("link") or "").strip()
                title = (item.findtext("title") or "").strip()
                desc = (item.findtext("description") or "").strip()
                if link.startswith("http"):
                    results.append(SearchResult(title=title or link, url=link, snippet=desc))
    except Exception:
        return results
    return results


async def _search_google_news_rss(query: str, max_results: int = 5) -> list[SearchResult]:
    """Search Google News RSS (HK-localized) when general web engines block bots."""
    results: list[SearchResult] = []
    try:
        has_cjk = any("\u4e00" <= ch <= "\u9fff" for ch in query)
        hl, ceid = ("zh-HK", "HK:zh-Hant") if has_cjk else ("en-HK", "HK:en")
        url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl={hl}&gl=HK&ceid={ceid}"
        async with httpx.AsyncClient(
            event_hooks={"request": [_check_request]},
            headers=DEFAULT_HEADERS, follow_redirects=True, timeout=12.0
        ) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                return results
            for item in ET.fromstring(resp.text).findall(".//item"):
                link = (item.findtext("link") or "").strip()
                title = (item.findtext("title") or "").strip()
                desc = BeautifulSoup(item.findtext("description") or "", "html.parser").get_text(" ", strip=True)
                source = item.find("source")
                publisher = source.get("url", "") if source is not None else ""
                if link.startswith(("https://", "http://")) and (title or desc):
                    snippet = desc or title
                    if publisher:
                        snippet += f" (Source: {publisher})"
                    results.append(SearchResult(title, link, snippet))
                    if len(results) >= max_results * 4:
                        break
    except Exception:
        return results
    return results


async def _search_wikipedia(query: str, max_results: int = 3) -> list[SearchResult]:
    results: list[SearchResult] = []
    try:
        has_cjk = any("\u4e00" <= ch <= "\u9fff" for ch in query)
        lang = "zh" if has_cjk else "en"
        api_url = (
            f"https://{lang}.wikipedia.org/w/api.php"
            f"?action=query&list=search&srsearch={quote_plus(query)}&srlimit={max_results}&format=json"
        )
        wiki_headers = {"User-Agent": "VeriMesh/0.3 (https://verimesh.onrender.com)"}
        async with httpx.AsyncClient(
            event_hooks={"request": [_check_request]}, headers=wiki_headers, timeout=10.0
        ) as client:
            resp = await client.get(api_url)
            resp.raise_for_status()
            items = resp.json().get("query", {}).get("search", [])
            for item in items:
                title = str(item.get("title", "")).strip()
                if not title:
                    continue
                snippet = BeautifulSoup(str(item.get("snippet", "")), "html.parser").get_text(" ", strip=True)
                page_url = f"https://{lang}.wikipedia.org/wiki/{quote_plus(title.replace(' ', '_'))}"
                results.append(SearchResult(title=title, url=page_url, snippet=snippet))
    except Exception:
        return results
    return results


async def search_web_resilient(query: str, max_results: int = 5) -> list[SearchResult]:
    """Combine providers so generic results and redirect links cannot crowd out alternatives."""
    if max_results <= 0 or not query.strip():
        return []
    primary = await search_web_ddg(query, max_results)
    if len(primary) >= max_results and all(not is_news_redirect(h.url) for h in primary):
        return primary[:max_results]

    keywords = _core_keywords(query)
    news, bing, wiki, lite = await asyncio.gather(
        _search_google_news_rss(query, max_results),
        _search_bing_rss(query, max_results),
        _search_wikipedia(keywords, max_results),
        _search_ddg_lite(query, max_results),
    )
    if keywords != query and len(news) < max_results:
        news += await _search_google_news_rss(keywords, max_results)

    unique = {}
    for row in zip_longest(primary, news, wiki, lite, bing):
        for hit in row:
            if hit and (hit.title or hit.snippet):
                previous = unique.get(hit.url)
                if not previous or len(hit.snippet) > len(previous.snippet):
                    unique[hit.url] = hit
    # HK feeds often use traditional characters for simplified query terms.
    variants = str.maketrans("強積對沖", "强积对冲")
    terms = keywords.lower().translate(variants).split()

    def relevance(hit: SearchResult) -> int:
        content = (hit.title + " " + hit.snippet).lower().translate(variants)
        return sum(term in content for term in terms) + sum(
            term in hit.title.lower().translate(variants) for term in terms
        )

    return sorted(unique.values(), key=relevance, reverse=True)[:max_results]


def _core_keywords(query: str) -> str:
    cleaned = re.sub(r"site:\S+|核验|核驗|取消|生效日期|具体|具體|安排|的|香港", " ", query)
    stop = {"the", "of", "for", "in", "what", "is", "official", "effective", "date", "when", "did", "guideline"}
    words = re.findall(r"[A-Za-z0-9]+|[一-鿿]+", cleaned)
    terms = list(dict.fromkeys(w for w in words if w.lower() not in stop))
    return " ".join(terms[:4]) or query
