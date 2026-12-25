"""Web Research Skill: resilient web search, clean extraction, and source tier grading."""

from __future__ import annotations

import asyncio
import io
import ipaddress
import json
import os
import socket
import re
import time
import weakref
import xml.etree.ElementTree as ET
from collections import OrderedDict
from itertools import zip_longest
from dataclasses import dataclass
from urllib.parse import parse_qs, quote_plus, unquote, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
}
WIKIMEDIA_HEADERS = {"User-Agent": "VeriMesh/0.3 (https://verimesh.onrender.com)"}


def _headers_for_url(url: str) -> dict[str, str]:
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    if host.endswith((".wikipedia.org", ".wikimedia.org")):
        return WIKIMEDIA_HEADERS
    return DEFAULT_HEADERS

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
    links: list[dict[str, str]] | None = None


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str
    publisher_url: str = ""


_ASSET_EXTS = (
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico",
    ".css", ".js", ".woff", ".woff2", ".ttf", ".zip", ".mp4", ".mp3",
)

_GENERIC_ENTITY_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "you", "your", "our", "their", "them",
    "will", "would", "could", "should", "must", "shall", "been", "being", "does",
    "did", "done", "get", "got", "use", "used", "using", "only", "also", "more",
    "most", "some", "any", "all", "both", "each", "other", "than", "then", "into",
    "over", "such", "about", "after", "before", "between", "through", "during",
    "under", "above", "below", "while", "where", "which", "who", "whom", "whose",
    "why", "how", "what", "when", "whether", "yes", "no", "if", "an", "at", "in",
    "on", "of", "to", "by", "or", "as", "be", "is", "it", "its", "own", "do",
    "can", "may", "per", "still", "side", "one", "two", "full", "total",
    "hong", "kong", "china", "scheme", "policy", "rules", "rule", "rate", "rates",
    "hongkong", "gov", "hk", "new", "verify", "confirm", "date", "time", "year",
    "years", "million", "billion", "hkd", "rmb", "usd", "percent",
    "香港", "中国", "中國", "计划", "計劃", "规则", "規則", "政策", "指引", "规定", "規定", "是否", "可以",
}


def extract_entity_terms(text: str) -> list[str]:
    """Return non-generic entity/domain terms so 'Hong Kong' alone cannot pass relevance checks."""
    raw = re.findall(r"[A-Za-z0-9.]{2,}|[\u4e00-\u9fff]{2,}", (text or "").lower())
    seen: dict[str, None] = {}
    for tok in raw:
        norm = tok.strip(".")
        if not norm or norm in _GENERIC_ENTITY_STOPWORDS:
            continue
        if norm.isdigit() and len(norm) <= 2:
            continue
        seen[norm] = None
    return list(seen.keys())


def _extract_same_domain_links(html: str, base_url: str, max_links: int = 40) -> list[dict[str, str]]:
    """Extract readable same-domain child links from main content first (skipping nav/header/footer)."""
    base_host = (urlparse(base_url).hostname or "").lower().rstrip(".")
    if not base_host:
        return []
    soup = BeautifulSoup(html, "html.parser")
    content_root = (
        soup.select_one("main, article, [role='main'], #main-content, #content, .main-content")
        or soup.body
        or soup
    )
    if content_root is not soup:
        # Work inside main content; strip nested nav/footer/header clutter only when body was selected.
        for chrome in content_root.select("header, footer, nav, .breadcrumb, .breadcrumbs, .sidebar"):
            chrome.decompose()

    def _collect(root) -> list[dict[str, str]]:
        seen: set[str] = {base_url.split("#", 1)[0]}
        out: list[dict[str, str]] = []
        for anchor in root.select("a[href]"):
            raw_href = str(anchor.get("href") or "").strip()
            if not raw_href or raw_href.startswith(("#", "mailto:", "javascript:", "tel:")):
                continue
            abs_url = urljoin(base_url, raw_href).split("#", 1)[0]
            parsed = urlparse(abs_url)
            if parsed.scheme not in ("http", "https"):
                continue
            host = (parsed.hostname or "").lower().rstrip(".")
            if host != base_host:
                continue
            path_lower = parsed.path.lower()
            if any(path_lower.endswith(ext) for ext in _ASSET_EXTS):
                continue
            if abs_url in seen:
                continue
            seen.add(abs_url)
            label = anchor.get_text(" ", strip=True)[:120]
            if not label and not path_lower.endswith(".pdf"):
                continue
            out.append({"url": abs_url, "text": label})
            if len(out) >= max_links:
                break
        return out

    results = _collect(content_root)
    if not results and content_root is not soup:
        results = _collect(soup)
    return results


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
FETCH_CACHE_TTL_SECONDS = 900.0  # 15 minutes
FETCH_CACHE_MAX_ENTRIES = 64

_FETCH_CACHE: OrderedDict[tuple[str, int], tuple[float, PageContent]] = OrderedDict()
_SHARED_CLIENTS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, httpx.AsyncClient] = (
    weakref.WeakKeyDictionary()
)


def clear_fetch_cache() -> None:
    """Clear in-memory page/PDF cache (useful for cold benchmarks and tests)."""
    _FETCH_CACHE.clear()


def _get_cached_page(url: str, max_chars: int) -> PageContent | None:
    key = (url, max_chars)
    entry = _FETCH_CACHE.get(key)
    if entry is None:
        return None
    ts, page = entry
    if time.monotonic() - ts > FETCH_CACHE_TTL_SECONDS:
        _FETCH_CACHE.pop(key, None)
        return None
    _FETCH_CACHE.move_to_end(key)
    return page


def _store_cached_page(url: str, max_chars: int, page: PageContent) -> None:
    if page.error or not page.text:
        return
    key = (url, max_chars)
    _FETCH_CACHE[key] = (time.monotonic(), page)
    _FETCH_CACHE.move_to_end(key)
    while len(_FETCH_CACHE) > FETCH_CACHE_MAX_ENTRIES:
        _FETCH_CACHE.popitem(last=False)


def _get_shared_client() -> httpx.AsyncClient:
    """Reuse a keep-alive AsyncClient per event loop to avoid repeated TLS handshakes."""
    loop = asyncio.get_running_loop()
    client = _SHARED_CLIENTS.get(loop)
    if client is None or client.is_closed:
        client = httpx.AsyncClient(
            event_hooks={"request": [_check_request]},
            follow_redirects=True,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
        _SHARED_CLIENTS[loop] = client
    return client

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


def _extract_pdf_text(raw_bytes: bytes, max_chars: int = 8000) -> str:
    """Extract readable text from PDF bytes using pypdf, bounded to max_chars."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(raw_bytes))
    parts: list[str] = []
    remaining = max_chars
    for page in reader.pages[:60]:
        chunk = (page.extract_text() or "").strip()
        if not chunk:
            continue
        parts.append(chunk[:remaining])
        remaining -= len(chunk) + 2
        if remaining <= 0:
            break
    return "\n\n".join(parts)[:max_chars].strip()


async def fetch_page(url: str, timeout: float = 8.0, max_chars: int = 8000) -> PageContent:
    """Fetch a single public web page, PDF, or JSON endpoint with keep-alive pooling & TTL cache."""
    safe, reason = await asyncio.to_thread(is_safe_public_url, url)
    if not safe:
        return PageContent(url=url, title="", text="", error=reason or "Blocked URL")
    if is_news_redirect(url):
        return PageContent(url, "", "", "Google News redirect")
    cached = _get_cached_page(url, max_chars)
    if cached is not None:
        return cached
    try:
        client = _get_shared_client()
        async with client.stream("GET", url, headers=_headers_for_url(url), timeout=timeout) as resp:
            resp.raise_for_status()
            final_url = str(resp.url)
            content_type = resp.headers.get("content-type", "").lower()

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
            truncated = False
            async for chunk in resp.aiter_bytes():
                total += len(chunk)
                if total > MAX_RESPONSE_BYTES:
                    chunks.append(chunk[: max(0, MAX_RESPONSE_BYTES - (total - len(chunk)))])
                    truncated = True
                    break
                chunks.append(chunk)
            raw_bytes = b"".join(chunks)

            if "application/pdf" in content_type or final_url.lower().split("?", 1)[0].endswith(".pdf"):
                pdf_title = urlparse(final_url).path.rsplit("/", 1)[-1] or "PDF Document"
                if truncated:
                    return PageContent(
                        url=final_url,
                        title=pdf_title,
                        text="",
                        error="PDF text extraction failed (response exceeded 2 MiB limit)",
                    )
                try:
                    extracted = await asyncio.to_thread(_extract_pdf_text, raw_bytes, max_chars)
                except Exception:
                    return PageContent(
                        url=final_url,
                        title=pdf_title,
                        text="",
                        error="PDF text extraction failed",
                    )
                if not extracted:
                    return PageContent(
                        url=final_url,
                        title=pdf_title,
                        text="",
                        error="PDF text extraction failed",
                    )
                page = PageContent(url=final_url, title=pdf_title, text=extracted)
                _store_cached_page(url, max_chars, page)
                return page

            encoding = resp.encoding or "utf-8"
            body_text = raw_bytes.decode(encoding, errors="replace")

            if "application/json" in content_type:
                try:
                    pretty = json.dumps(json.loads(body_text), ensure_ascii=False, indent=2)
                except Exception:
                    pretty = body_text
                page = PageContent(
                    url=final_url,
                    title=urlparse(final_url).netloc or "JSON Endpoint",
                    text=pretty[:max_chars],
                )
                _store_cached_page(url, max_chars, page)
                return page

            title, text = _clean_html(body_text, max_chars=max_chars)
            links = _extract_same_domain_links(body_text, final_url)
            page = PageContent(url=final_url, title=title, text=text, links=links)
            _store_cached_page(url, max_chars, page)
            return page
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
            if (urlparse(str(resp.url)).hostname or "").lower() == "cn.bing.com":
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
                    results.append(SearchResult(title, link, snippet, publisher_url=publisher))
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
        async with httpx.AsyncClient(
            event_hooks={"request": [_check_request]}, headers=WIKIMEDIA_HEADERS, timeout=10.0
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


async def _search_tavily(query: str, max_results: int = 5) -> list[SearchResult]:
    """Optional API-backed web search when TAVILY_API_KEY is configured."""
    api_key = os.getenv("TAVILY_API_KEY", "").strip()
    if not api_key:
        return []
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(
                "https://api.tavily.com/search",
                json={"api_key": api_key, "query": query, "max_results": max_results},
            )
            if resp.status_code != 200:
                return []
            items = resp.json().get("results", [])
            return [
                SearchResult(
                    title=str(item.get("title") or item.get("url") or ""),
                    url=str(item.get("url") or ""),
                    snippet=str(item.get("content") or ""),
                )
                for item in items[:max_results]
                if str(item.get("url") or "").startswith(("http://", "https://"))
            ]
    except Exception:
        return []


def _query_terms(keywords: str) -> list[str]:
    return extract_entity_terms(keywords)


async def search_web_resilient(query: str, max_results: int = 5) -> list[SearchResult]:
    """Combine providers with strict relevance filtering so off-topic hits cannot pollute evidence."""
    if max_results <= 0 or not query.strip():
        return []
    tavily_hits = await _search_tavily(query, max_results)
    if tavily_hits:
        return tavily_hits[:max_results]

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

    unique: dict[str, SearchResult] = {}
    for row in zip_longest(primary, news, wiki, lite, bing):
        for hit in row:
            if hit and (hit.title or hit.snippet):
                previous = unique.get(hit.url)
                if not previous or len(hit.snippet) > len(previous.snippet):
                    unique[hit.url] = hit

    terms = _query_terms(keywords)
    tier_rank = {"Tier 1 (Official/Primary)": 2, "Tier 2 (Authoritative)": 1, "Tier 3 (Secondary/Web)": 0}

    def relevance(hit: SearchResult) -> tuple[int, int, int]:
        content = (hit.title + " " + hit.snippet).lower()
        title_lower = hit.title.lower()
        matched_distinct = sum(term in content for term in terms)
        term_score = matched_distinct + sum(term in title_lower for term in terms)
        effective_url = hit.publisher_url or hit.url
        auth_boost = tier_rank.get(evaluate_source_tier(effective_url), 0)
        return (matched_distinct, term_score, auth_boost)

    candidates = list(unique.values())
    if terms:
        min_distinct = min(2, len(terms))
        candidates = [h for h in candidates if relevance(h)[0] >= min_distinct]
    return sorted(candidates, key=relevance, reverse=True)[:max_results]


def _core_keywords(query: str) -> str:
    """Strip search operators and pure filler/stop words while preserving jurisdiction and predicates."""
    cleaned = re.sub(r"site:\S+", " ", query)
    zh_fillers = ("请问", "請問", "关于", "關於", "是否", "以及", "的", "了", "吗", "嗎", "呢")
    for filler in zh_fillers:
        cleaned = cleaned.replace(filler, " ")
    en_stop = {
        "the", "of", "for", "in", "on", "at", "to", "a", "an",
        "what", "when", "where", "which", "is", "are", "was", "were",
        "did", "does", "do", "can", "under", "and", "or",
    }
    words = re.findall(r"[A-Za-z0-9.]+|[\u4e00-\u9fff]+", cleaned)
    terms = list(dict.fromkeys(w for w in words if w.lower() not in en_stop))
    return " ".join(terms[:8]) or query
