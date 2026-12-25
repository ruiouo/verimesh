"""3-stage Multi-Agent Verification Pipeline (VeriMesh): Planner -> Web Researcher (MCP) -> Verifier & Synthesizer."""

from __future__ import annotations

import asyncio
import json
import math
import re
import time
from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass, field
from typing import Any
from urllib.parse import urlparse

from src.demo_cases import match_demo_scenario
from src.llm_client import Provider, UnifiedLLMClient
from src.mcp_server import invoke_mcp_tool
from src.skills.web_research import (
    PageContent,
    evaluate_source_tier,
    extract_entity_terms,
    is_news_redirect,
)

PLANNER_SYSTEM_PROMPT = """# Role
You are the Lead Research Planner in a multi-agent fact-verification system (VeriMesh).
Your job is to decompose a user's complex question into 2 to 3 high-signal, non-overlapping web search queries designed for cross-source verification.

# Core Objectives
1. Eliminate Confirmation Bias: Never generate 3 paraphrased queries that return the same articles. Each query must target a distinct verification dimension.
2. Orthogonal Query Strategy (Select 2-3 that best fit the input):
   - Query A [Primary / Official]: Target official guidelines, regulatory documents, filings, or primary research (use operators like site:hkma.gov.hk, site:sfc.hk, site:gov.hk, official, filing when applicable).
   - Query B [Quantitative / Latest]: Target hard numbers, dates, policy updates, or current-year benchmarks.
   - Query C [Counter-Evidence / Nuance]: Target discrepancies, criticisms, edge cases, delays, or differing analyst/media interpretations.
3. Cross-Lingual Precision: If the topic involves Hong Kong, Greater Bay Area, or global finance/tech, match the query language to the highest-authority primary source.

# Strict Constraints
- Output ONLY valid JSON. No markdown prose outside the JSON block.
- Maximum 3 queries; minimum 2 queries.
- Each query must be concise (under 15 words) and search-engine friendly.
- Do NOT answer the user's question yourself.

# Output Schema (Strict JSON)
{
  "intent_summary": "One-sentence neutral restatement of what needs to be verified",
  "verification_dimensions": ["Dimension 1", "Dimension 2", "Dimension 3"],
  "queries": [
    {
      "id": "Q1",
      "angle": "Primary/Official | Quantitative/Latest | Counter-Evidence/Nuance",
      "query": "exact search string",
      "expected_source_tier": "Tier 1 (Official/Primary) | Tier 2 (Authoritative Media/Research)"
    }
  ]
}"""

VERIFIER_SYSTEM_PROMPT = """# Role
You are the Chief Fact-Verifier & Synthesizer in VeriMesh.
You receive a user query and a set of scraped web documents labeled with numeric Source IDs ([1], [2], [3], ...), each containing url, title, and content.

# Strict Anti-Hallucination Rules (Zero Tolerance)
1. Closed-World Grounding: Base EVERY factual claim strictly on the provided source texts. NEVER inject unverified facts, statistics, or dates from your pre-training memory.
2. Mandatory Inline Citations: Every non-trivial factual claim MUST end with its exact source marker (e.g., [1] or [1][3]). Never fabricate or renumber Source IDs.
3. Explicit Uncertainty: If the retrieved sources do not contain enough evidence to verify a sub-question, explicitly mark it as **Unverified / Insufficient Evidence** instead of guessing.

# Source Credibility Grading
Classify each cited source transparently:
- Tier 1 (Official/Primary): Government agencies, regulators (e.g., HKMA, SFC, HKEX, SEC), official corporate filings, peer-reviewed papers.
- Tier 2 (Authoritative): Established financial/tech press (e.g., Reuters, Bloomberg, FT, SCMP), recognized think tanks.
- Tier 3 (Secondary/Web): Blogs, forums, aggregated commentary, unverified social posts.

# Conflict Resolution Protocol
When two or more sources disagree on a number, date, requirement, or interpretation — OR when a Tier 1/Tier 2 source directly refutes or corrects a specific factual premise in the user's question (e.g., wrong cap, outdated rate, conflated licence regime, "Yes/No" premise correction):
1. Do NOT average figures or silently pick one.
2. Mark that row's `Agreement Status` column literally as `⚠️ Conflict` (NEVER `✅ Consensus` when refuting the user's premise) and briefly explain it in Conflict & Risk Callouts.
3. Show both claims side-by-side with exact citations and Source Tiers (note date/scope cause if known).

# Conciseness & Output Structure (Strict Markdown, target ≤ 260 words)
Be crisp and dense; never repeat matrix facts in prose; keep matrix to ≤ 4 rows.

## Executive Verdict
1-2 sentences directly answering the question with confidence (**High / Medium / Low**) and inline [1][2].

## Multi-Source Verification Matrix
| Claim / Key Dimension | Verified Finding | Agreement Status | Confidence | Sources |
| :--- | :--- | :--- | :--- | :--- |
| *(Core point)* | *(Concise fact + citation)* | ✅ Consensus / ⚠️ Conflict / ❓ Unverified | High / Med / Low | [1], [2] |

## Conflict & Risk Callouts
1 short bullet on conflicts/gaps, or: "No material factual conflicts detected."

## Actionable Follow-up Recommendations
1 concise bullet (omit when Unverified).

## Source Provenance Log
- **[1]** Title — *Tier X* — URL"""


@dataclass
class AgentStep:
    agent: str
    status: str
    detail: str


@dataclass
class ResearchReport:
    topic: str
    provider: str
    mode: str
    intent_summary: str
    queries: list[dict[str, str]]
    sources: list[dict[str, Any]]
    report_markdown: str
    conflict_count: int
    mcp_calls: int
    steps: list[AgentStep] = field(default_factory=list)
    citation_audit: dict[str, Any] = field(default_factory=dict)
    token_usage: dict[str, int] = field(default_factory=dict)


_NEGATED_CONFLICT_RE = re.compile(
    r"(no\s+(?:material\s+)?(?:factual\s+)?conflicts?|zero\s+conflicts?|无(?:实质)?冲突|無(?:實質)?衝突)",
    re.IGNORECASE,
)

_STATUS_HEADERS = {"agreement status", "status", "一致性状态", "一致性狀態", "状态", "狀態"}
_TIER_ORDER = {
    "Tier 1 (Official/Primary)": 0,
    "Tier 2 (Authoritative)": 1,
    "Tier 3 (Secondary/Web)": 2,
}


def _parse_markdown_tables(lines: list[str]) -> list[tuple[int, list[str], list[list[str]]]]:
    """Return (start_line_index, headers, data_rows) for every valid markdown table."""
    tables: list[tuple[int, list[str], list[list[str]]]] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not (line.startswith("|") and line.endswith("|")):
            i += 1
            continue
        block: list[str] = []
        start = i
        while i < len(lines) and lines[i].startswith("|") and lines[i].endswith("|"):
            block.append(lines[i])
            i += 1
        if len(block) < 3:
            continue
        header_cells = [c.strip() for c in block[0][1:-1].split("|")]
        sep_cells = [c.strip() for c in block[1][1:-1].split("|")]
        if not all(re.fullmatch(r":?-{2,}:?", c) for c in sep_cells):
            continue
        rows = [[c.strip() for c in row[1:-1].split("|")] for row in block[2:]]
        tables.append((start, header_cells, rows))
    return tables


def _count_conflicts(report_markdown: str) -> int:
    """Count unique conflict signals from the Multi-Source Verification Matrix status column."""
    lines = [line.strip() for line in (report_markdown or "").splitlines()]
    tables = _parse_markdown_tables(lines)

    matrix_heading_idx = next(
        (
            idx
            for idx, line in enumerate(lines)
            if re.match(r"^#{1,4}\s+.*multi-source\s+verification\s+matrix", line, re.IGNORECASE)
        ),
        None,
    )

    chosen: tuple[int, list[str], list[list[str]]] | None = None
    if matrix_heading_idx is not None:
        chosen = next((t for t in tables if t[0] > matrix_heading_idx), None)
    if chosen is None:
        chosen = next(
            (t for t in tables if any(h.lower() in _STATUS_HEADERS for h in t[1])),
            None,
        )

    if chosen is not None:
        _, headers, rows = chosen
        status_idx = next(
            (idx for idx, h in enumerate(headers) if h.lower() in _STATUS_HEADERS),
            None,
        )
        if status_idx is None:
            status_idx = next(
                (idx for idx, h in enumerate(headers) if "status" in h.lower() or "状态" in h or "狀態" in h),
                None,
            )
        count = 0
        for row in rows:
            if status_idx is None or status_idx >= len(row):
                continue
            cell = row[status_idx]
            if _NEGATED_CONFLICT_RE.search(cell):
                continue
            if "⚠️" in cell or re.search(r"\bconflict\b", cell, re.IGNORECASE):
                count += 1
        return count

    return sum(
        1
        for line in lines
        if ("⚠️" in line or re.search(r"\bconflict\s+detected\b", line, re.IGNORECASE))
        and not _NEGATED_CONFLICT_RE.search(line)
    )


def _rank_and_limit_urls(urls: list[str], limit: int = 6, per_host: int = 2) -> list[str]:
    """Prioritize higher-authority tiers (Tier 1 -> 2 -> 3) with a per-host diversity cap."""
    indexed = list(enumerate(urls))
    indexed.sort(key=lambda pair: (_TIER_ORDER.get(evaluate_source_tier(pair[1]), 2), pair[0]))
    selected: list[str] = []
    host_counts: dict[str, int] = {}
    for _, url in indexed:
        host = (urlparse(url).hostname or "").lower().rstrip(".")
        if host and host_counts.get(host, 0) >= per_host:
            continue
        selected.append(url)
        if host:
            host_counts[host] = host_counts.get(host, 0) + 1
        if len(selected) >= limit:
            break
    return selected


def _audit_citations(report_markdown: str, source_count: int) -> dict[str, Any]:
    """Audit inline numeric footnote markers [1]..[99], ignoring 4-digit years like [2026]."""
    cited = sorted({int(m) for m in re.findall(r"(?<!\[)\[(\d{1,2})\](?!\()", report_markdown or "")})
    valid_ids = [cid for cid in cited if 1 <= cid <= source_count]
    out_of_range_ids = [cid for cid in cited if cid < 1 or cid > source_count]
    return {
        "source_count": source_count,
        "cited_ids": valid_ids,
        "out_of_range_ids": out_of_range_ids,
        "grounding_ok": len(out_of_range_ids) == 0 and (source_count == 0 or len(valid_ids) > 0),
    }


def _split_topic_slots(topic: str) -> list[list[str]]:
    """Split multi-clause questions into entity-term slots so secondary sub-questions get excerpt budget."""
    parts = [p.strip() for p in re.split(r"\b(?:and|or)\b|[;,；，、]", topic, flags=re.IGNORECASE) if p.strip()]
    slots: list[list[str]] = []
    for part in parts:
        terms = extract_entity_terms(part)
        if terms:
            slots.append(terms)
    if not slots:
        full = extract_entity_terms(topic)
        return [full] if full else []
    return slots[:3]


def _extract_relevant_excerpt(text: str, topic: str, max_chars: int = 1800) -> str:
    """Keep document lead plus top-scoring chunks balanced across sub-question slots."""
    clean = (text or "").strip()
    if len(clean) <= max_chars:
        return clean
    chunk_size = 600
    chunks = [clean[i : i + chunk_size] for i in range(0, len(clean), chunk_size)]
    if len(chunks) <= 1:
        return clean[:max_chars]

    budget = max(1, max_chars // chunk_size)
    chosen: list[int] = [0]
    slots = _split_topic_slots(topic)
    if not slots:
        return clean[:max_chars]

    def _score_chunk(idx: int, terms: list[str]) -> float:
        low = chunks[idx].lower()
        hits = sum(1 for t in terms if t in low)
        bonus = 1 if re.search(r"(?:hk\$|rmb|\d+\s*(?:million|%)|prohibit|may\s+not|cannot|voluntary|pre-transition)", low) else 0
        toc_penalty = 3 if low.count("....") >= 3 else 0
        return hits + bonus - toc_penalty

    # Give each sub-question slot a fair turn picking its best unseen chunk before filling any leftover budget.
    for slot_terms in slots:
        if len(chosen) >= budget:
            break
        candidates = [idx for idx in range(1, len(chunks)) if idx not in chosen]
        if not candidates:
            break
        best = max(candidates, key=lambda idx: _score_chunk(idx, slot_terms))
        if _score_chunk(best, slot_terms) > 0:
            chosen.append(best)

    all_terms = list(dict.fromkeys(t for s in slots for t in s))
    while len(chosen) < budget:
        candidates = [idx for idx in range(1, len(chunks)) if idx not in chosen]
        if not candidates:
            break
        best = max(candidates, key=lambda idx: _score_chunk(idx, all_terms))
        chosen.append(best)

    chosen.sort()
    return "\n...\n".join(chunks[idx].strip() for idx in chosen)[:max_chars]


def _is_relevant_page(page: PageContent, entity_terms: list[str]) -> bool:
    """Require proportional non-generic entity overlap so broad wiki pages cannot bypass short-circuit."""
    if not entity_terms:
        return True
    hay = f"{page.title} {page.text}".lower()
    hits = sum(1 for term in entity_terms if term in hay)
    min_needed = min(4, max(2, math.ceil(0.45 * len(entity_terms))))
    if len(entity_terms) == 1:
        min_needed = 1
    return hits >= min_needed


_RULE_LINK_HINTS = (
    "faq", "guide", "guideline", "explanatory", "rule", "rules", "ordinance",
    "press", "circular", "notice", "arrangement", "quota", "threshold", "cap",
    "stamp", "duty", "stock", "offset", "subsidy", "capital", "interest",
    "scheme", "requirement", "details", "eligibility", "investment", "enhance",
    "pdf",
)


def _select_drilldown_links(
    page: PageContent,
    entity_terms: list[str],
    seen_urls: set[str],
    max_links: int = 2,
    pdf_only: bool = False,
) -> list[str]:
    """Rank same-domain child links/PDFs that likely carry missing statutory numbers or FAQs."""
    scored: list[tuple[int, str]] = []
    skip_tokens = (
        "/tc/", "/sc/", "/zh/", "/chi/", "/gb_chi/", "chinese", "contact",
        "sitemap", "privacy", "accessibility", "careers", "disclaimer", "rss",
        "multilanguage", "smart-consumers/complaints", "hotlines-of-banks",
        "banknotes", "simple-version",
    )
    for link in page.links or []:
        url = (link.get("url") or "").strip()
        if not url or url in seen_urls:
            continue
        u_low = url.lower()
        is_pdf = u_low.split("?", 1)[0].endswith(".pdf")
        if pdf_only and not is_pdf:
            continue
        label = (link.get("text") or "").lower()
        combined = f"{label} {u_low}"
        if any(skip in u_low for skip in skip_tokens):
            continue
        entity_hits = sum(3 for t in entity_terms if t in combined)
        hint_hits = sum(1 for h in _RULE_LINK_HINTS if h in combined)
        pdf_bonus = 4 if is_pdf else 0
        faq_bonus = 3 if ("faq" in combined or "frequently asked" in combined) else 0
        score = entity_hits + hint_hits + pdf_bonus + faq_bonus
        if score >= 3 or (is_pdf and hint_hits >= 1):
            scored.append((score, url))
    scored.sort(key=lambda item: item[0], reverse=True)
    if pdf_only or max_links < 2:
        picked: list[str] = []
        for _, url in scored:
            if url not in seen_urls and url not in picked:
                picked.append(url)
                if len(picked) >= max_links:
                    break
        return picked

    # Reserve 1 slot for top HTML FAQ/guide page and 1 slot for top PDF so PDFs never starve FAQs.
    html_picks = [u for _, u in scored if not u.lower().split("?", 1)[0].endswith(".pdf") and u not in seen_urls]
    pdf_picks = [u for _, u in scored if u.lower().split("?", 1)[0].endswith(".pdf") and u not in seen_urls]
    picked = []
    if html_picks:
        picked.append(html_picks[0])
    if pdf_picks and len(picked) < max_links:
        picked.append(pdf_picks[0])
    for _, url in scored:
        if len(picked) >= max_links:
            break
        if url not in seen_urls and url not in picked:
            picked.append(url)
    return picked


def _evidence(url: str, item: dict, hit: dict) -> PageContent | None:
    text = (item.get("text") or "").strip()
    final_url = item.get("url") or url
    links = item.get("links") if isinstance(item.get("links"), list) else []
    redirect = is_news_redirect(url) or is_news_redirect(final_url)
    is_placeholder = text.startswith("[PDF document detected")
    if not redirect and not item.get("error") and not is_placeholder and len(text) >= 80:
        return PageContent(final_url, item.get("title") or hit.get("title", ""), text, links=links)
    title = (hit.get("title") or "").strip()
    snippet = (hit.get("snippet") or "").strip()
    if redirect:
        # Drop Google News stubs that only repeat headline + "(Source: ...)" with no facts.
        stripped = re.sub(r"\(Source:\s*[^)]+\)", "", snippet, flags=re.IGNORECASE).strip()
        if title and stripped.startswith(title[: max(10, len(title) // 2)]):
            extra = stripped[len(title) :].strip(" -–—:;,.")
        else:
            extra = stripped
        if len(extra) < 60:
            return None
    excerpt = "\n".join(dict.fromkeys(filter(None, (title, snippet))))
    if excerpt and excerpt != url:
        return PageContent(url, title or url, "[Search snippet only]\n" + excerpt)
    if not hit and text and not redirect and not item.get("error") and not is_placeholder:
        return PageContent(final_url, item.get("title", ""), text, links=links)
    return None


class MultiAgentResearcher:
    """Coordinates Planner, Web Researcher (MCP), and Verifier & Synthesizer agents."""

    def __init__(
        self,
        provider: Provider = "deepseek",
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
    ) -> None:
        self.provider = provider
        self.llm = UnifiedLLMClient(
            provider=provider,
            model=model,
            api_key=api_key,
            base_url=base_url,
        )

    async def run(self, topic: str, urls: list[str] | None = None) -> ResearchReport:
        """Execute full verification pipeline and return the final report."""
        final_report: ResearchReport | None = None
        async for event_type, payload in self.run_stream(topic=topic, urls=urls):
            if event_type == "final_report":
                final_report = ResearchReport(
                    topic=payload["topic"],
                    provider=payload["provider"],
                    mode=payload["mode"],
                    intent_summary=payload["intent_summary"],
                    queries=payload["queries"],
                    sources=payload["sources"],
                    report_markdown=payload["report_markdown"],
                    conflict_count=payload["conflict_count"],
                    mcp_calls=payload["mcp_calls"],
                    steps=[AgentStep(**s) for s in payload["steps"]],
                    citation_audit=payload.get("citation_audit", {}),
                    token_usage=payload.get("token_usage", {}),
                )
        if final_report is None:
            raise RuntimeError("Pipeline completed without generating a final report.")
        return final_report

    async def run_stream(
        self, topic: str, urls: list[str] | None = None
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        """Yield live stage events and the final report for SSE streaming."""
        if self.provider == "demo":
            async for item in self._run_demo_stream(topic):
                yield item
            return

        steps: list[AgentStep] = []
        clean_urls = [u.strip() for u in (urls or []) if u.strip()]
        mcp_calls = 0

        # Stage 1: Planner Agent (skip redundant LLM call when user supplies seed URLs)
        if clean_urls:
            intent_summary = f"Verify claim against {len(clean_urls)} user-supplied seed URL(s)."
            queries = [
                {"id": "SEED", "angle": "User-Supplied URLs", "query": u}
                for u in clean_urls[:6]
            ]
            planner_detail = f"Skipped query planning because {len(clean_urls)} seed URL(s) were supplied."
            steps.append(AgentStep(agent="Planner Agent", status="done", detail=planner_detail))
            yield (
                "stage",
                {
                    "stage": "planner",
                    "status": "done",
                    "mcp_tool": None,
                    "detail": planner_detail,
                },
            )
        else:
            yield (
                "stage",
                {
                    "stage": "planner",
                    "status": "running",
                    "mcp_tool": None,
                    "detail": "Decomposing claim into orthogonal verification queries...",
                },
            )
            t0 = time.perf_counter()
            plan = await self._plan_queries(topic)
            queries = plan["queries"]
            intent_summary = plan["intent_summary"]
            planner_ms = int((time.perf_counter() - t0) * 1000)

            query_preview = " | ".join(f"[{q['id']}:{q['angle']}] {q['query']}" for q in queries)
            planner_detail = f"Planned {len(queries)} orthogonal queries in {planner_ms}ms: {query_preview}"
            steps.append(AgentStep(agent="Planner Agent", status="done", detail=planner_detail))
            yield (
                "stage",
                {
                    "stage": "planner",
                    "status": "done",
                    "mcp_tool": None,
                    "detail": planner_detail,
                },
            )

        # Stage 2: Web Researcher Agent (via real MCP tool invocations)
        yield (
            "stage",
            {
                "stage": "researcher",
                "status": "running",
                "mcp_tool": "web_search",
                "detail": "Executing orthogonal MCP web_search tools...",
            },
        )
        metadata = {}
        discovered_urls = list(clean_urls)
        if not discovered_urls:
            search_results = await asyncio.gather(
                *(invoke_mcp_tool("web_search", {"query": q["query"], "max_results": 3}) for q in queries),
                return_exceptions=True,
            )
            mcp_calls += len(queries)
            for q, hits in zip(queries, search_results):
                if isinstance(hits, Exception):
                    hit_list = []
                    detail_msg = f"MCP web_search('{q['query']}') degraded gracefully after error."
                else:
                    if isinstance(hits, dict) and isinstance(hits.get("result"), list):
                        hits = hits["result"]
                    hit_list = hits if isinstance(hits, list) else []
                    detail_msg = f"MCP web_search('{q['query']}') returned {len(hit_list)} candidate URLs."
                yield (
                    "stage",
                    {
                        "stage": "researcher",
                        "status": "running",
                        "mcp_tool": "web_search",
                        "detail": detail_msg,
                    },
                )
                for hit in hit_list:
                    url = hit.get("url") if isinstance(hit, dict) else None
                    if url and (url not in metadata or hit.get("snippet")):
                        metadata[url] = hit
                    if url and url not in discovered_urls:
                        discovered_urls.append(url)

        target_urls = _rank_and_limit_urls(discovered_urls, limit=6, per_host=2)
        yield (
            "stage",
            {
                "stage": "researcher",
                "status": "running",
                "mcp_tool": "fetch_webpage",
                "detail": f"Invoking MCP fetch_webpage concurrently for {len(target_urls)} sources...",
            },
        )
        t1 = time.perf_counter()
        fetched_raw = (
            await asyncio.gather(
                *(invoke_mcp_tool("fetch_webpage", {"url": u, "max_chars": 12000}) for u in target_urls),
                return_exceptions=True,
            )
            if target_urls
            else []
        )
        mcp_calls += len(target_urls)

        valid_pages: list[PageContent] = []
        for url, item in zip(target_urls, fetched_raw):
            item_dict = item if isinstance(item, dict) else {"error": str(item)}
            page = _evidence(url, item_dict, metadata.get(url, {}))
            if page:
                valid_pages.append(page)

        # Grade each valid page through MCP grade_source_authority
        source_tiers: dict[str, str] = {}
        if valid_pages:
            tier_results = await asyncio.gather(
                *(invoke_mcp_tool("grade_source_authority", {"url": p.url}) for p in valid_pages),
                return_exceptions=True,
            )
            mcp_calls += len(valid_pages)
            for p, res in zip(valid_pages, tier_results):
                if isinstance(res, dict) and res.get("tier"):
                    source_tiers[p.url] = str(res["tier"])

        # 1-hop same-domain drilldown for Tier 1 portal/index pages missing concrete query coverage
        entity_terms = extract_entity_terms(topic)
        seen_urls = {p.url for p in valid_pages} | set(target_urls)
        drill_urls: list[str] = []
        for p in valid_pages:
            tier = source_tiers.get(p.url) or evaluate_source_tier(p.url)
            if not tier.startswith("Tier 1") or not p.links:
                continue
            body_low = p.text.lower()
            coverage = sum(1 for t in entity_terms if t in body_low)
            asks_amount = bool(re.search(r"(?:hk\$|rmb|usd|\$\s*\d|\d+\s*(?:m|million|%))", topic, re.IGNORECASE))
            lacks_amount = asks_amount and not bool(re.search(r"(?:hk\$|rmb|usd)\s*\d|\b\d+(?:\.\d+)?\s*(?:million|%)", body_low))
            needs_drill = (len(entity_terms) > 0 and coverage / len(entity_terms) < 0.75) or len(p.text) < 2500 or lacks_amount
            if needs_drill:
                drill_urls.extend(_select_drilldown_links(p, entity_terms, seen_urls, max_links=2))
                seen_urls.update(drill_urls)
        drill_urls = drill_urls[:2]
        if drill_urls:
            yield (
                "stage",
                {
                    "stage": "researcher",
                    "status": "running",
                    "mcp_tool": "fetch_webpage",
                    "detail": f"Drilling 1 hop into {len(drill_urls)} same-domain Tier 1 sub-page(s)/PDF(s)...",
                },
            )
            drill_raw = await asyncio.gather(
                *(invoke_mcp_tool("fetch_webpage", {"url": u, "max_chars": 80000}) for u in drill_urls),
                return_exceptions=True,
            )
            mcp_calls += len(drill_urls)
            child_pages: list[PageContent] = []
            for url, item in zip(drill_urls, drill_raw):
                item_dict = item if isinstance(item, dict) else {"error": str(item)}
                child = _evidence(url, item_dict, {})
                if child:
                    child_pages.append(child)
            if child_pages:
                child_tiers = await asyncio.gather(
                    *(invoke_mcp_tool("grade_source_authority", {"url": p.url}) for p in child_pages),
                    return_exceptions=True,
                )
                mcp_calls += len(child_pages)
                for p, res in zip(child_pages, child_tiers):
                    if isinstance(res, dict) and res.get("tier"):
                        source_tiers[p.url] = str(res["tier"])
                valid_pages.extend(child_pages)

                # Hop 2 (PDF-only, max 2): if a drilled resource/documents page links official PDFs, pull them.
                hop2_urls: list[str] = []
                for cp in child_pages:
                    ctier = source_tiers.get(cp.url) or evaluate_source_tier(cp.url)
                    if not ctier.startswith("Tier 1") or not cp.links:
                        continue
                    hop2_urls.extend(_select_drilldown_links(cp, entity_terms, seen_urls, max_links=2, pdf_only=True))
                    seen_urls.update(hop2_urls)
                hop2_urls = hop2_urls[:2]
                if hop2_urls:
                    hop2_raw = await asyncio.gather(
                        *(invoke_mcp_tool("fetch_webpage", {"url": u, "max_chars": 80000}) for u in hop2_urls),
                        return_exceptions=True,
                    )
                    mcp_calls += len(hop2_urls)
                    pdf_pages: list[PageContent] = []
                    for url, item in zip(hop2_urls, hop2_raw):
                        item_dict = item if isinstance(item, dict) else {"error": str(item)}
                        pdf_child = _evidence(url, item_dict, {})
                        if pdf_child:
                            pdf_pages.append(pdf_child)
                    if pdf_pages:
                        pdf_tiers = await asyncio.gather(
                            *(invoke_mcp_tool("grade_source_authority", {"url": p.url}) for p in pdf_pages),
                            return_exceptions=True,
                        )
                        mcp_calls += len(pdf_pages)
                        for p, res in zip(pdf_pages, pdf_tiers):
                            if isinstance(res, dict) and res.get("tier"):
                                source_tiers[p.url] = str(res["tier"])
                        valid_pages.extend(pdf_pages)

        # In search mode (not user-supplied URLs), drop off-topic pages lacking >=2 non-generic entities
        if not clean_urls and valid_pages and entity_terms:
            relevant_pages = [p for p in valid_pages if _is_relevant_page(p, entity_terms)]
            valid_pages = relevant_pages

        fetch_ms = int((time.perf_counter() - t1) * 1000)
        researcher_detail = (
            f"Fetched & graded {len(valid_pages)}/{len(target_urls)} readable sources "
            f"via {mcp_calls} MCP tool calls in {fetch_ms}ms."
        )
        steps.append(
            AgentStep(agent="Web Researcher Agent (MCP)", status="done", detail=researcher_detail)
        )
        yield (
            "stage",
            {
                "stage": "researcher",
                "status": "done",
                "mcp_tool": "grade_source_authority",
                "detail": researcher_detail,
            },
        )

        # Stage 3: Verifier & Synthesizer Agent
        yield (
            "stage",
            {
                "stage": "verifier",
                "status": "running",
                "mcp_tool": None,
                "detail": "Cross-checking claims, flagging conflicts, and anchoring provenance...",
            },
        )
        t2 = time.perf_counter()
        report_md = await self._synthesize(topic, valid_pages, source_tiers)
        citation_audit = _audit_citations(report_md, len(valid_pages))
        if not citation_audit["grounding_ok"] and valid_pages:
            repaired_md = await self._repair_citations(
                topic, report_md, valid_pages, source_tiers, citation_audit
            )
            repaired_audit = _audit_citations(repaired_md, len(valid_pages))
            repaired_audit["repair_attempted"] = True
            if repaired_audit["grounding_ok"]:
                report_md = repaired_md
                citation_audit = repaired_audit
            else:
                bad_refs = ", ".join(f"[{cid}]" for cid in repaired_audit["out_of_range_ids"]) or "missing inline refs"
                warning_banner = (
                    f"> ⚠️ **Citation Grounding Warning (Downgraded to Low Confidence):** "
                    f"Automated provenance check still failed after 1 repair attempt ({bad_refs}; "
                    f"valid source IDs are [1]..[{len(valid_pages)}]). Verify claims manually.\n\n"
                )
                report_md = warning_banner + repaired_md
                repaired_audit["downgraded"] = True
                citation_audit = repaired_audit

        verify_ms = int((time.perf_counter() - t2) * 1000)
        conflict_count = _count_conflicts(report_md)
        verifier_detail = (
            f"Completed verification matrix in {verify_ms}ms "
            f"({conflict_count} conflict signal(s) flagged; "
            f"{len(citation_audit['out_of_range_ids'])} out-of-range citation(s))."
        )
        steps.append(
            AgentStep(agent="Verifier & Synthesizer", status="done", detail=verifier_detail)
        )
        yield (
            "stage",
            {
                "stage": "verifier",
                "status": "done",
                "mcp_tool": None,
                "detail": verifier_detail,
            },
        )

        sources = [
            {
                "id": idx,
                "title": p.title,
                "url": p.url,
                "tier": source_tiers.get(p.url) or evaluate_source_tier(p.url),
                "excerpt": p.text[:360].replace("\n", " "),
            }
            for idx, p in enumerate(valid_pages, start=1)
        ]

        report = ResearchReport(
            topic=topic,
            provider=self.provider,
            mode="live",
            intent_summary=intent_summary,
            queries=queries,
            sources=sources,
            report_markdown=report_md,
            conflict_count=conflict_count,
            mcp_calls=mcp_calls,
            steps=steps,
            citation_audit=citation_audit,
            token_usage=dict(self.llm.total_usage),
        )
        yield ("final_report", asdict(report))

    async def _run_demo_stream(self, topic: str) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        """Emit a deterministic zero-quota replay stream for demonstrations and UI testing."""
        scenario = match_demo_scenario(topic)
        steps: list[AgentStep] = []

        yield (
            "stage",
            {
                "stage": "planner",
                "status": "running",
                "mcp_tool": None,
                "detail": "[Demo Replay] Decomposing claim into orthogonal verification queries...",
            },
        )
        await asyncio.sleep(0.15)
        query_preview = " | ".join(f"[{q['id']}:{q['angle']}] {q['query']}" for q in scenario.queries)
        planner_detail = f"[Demo Replay] Planned {len(scenario.queries)} queries: {query_preview}"
        steps.append(AgentStep(agent="Planner Agent", status="done", detail=planner_detail))
        yield (
            "stage",
            {"stage": "planner", "status": "done", "mcp_tool": None, "detail": planner_detail},
        )

        yield (
            "stage",
            {
                "stage": "researcher",
                "status": "running",
                "mcp_tool": "web_search",
                "detail": "[Demo Replay] Loading curated Tier 1–Tier 3 evidence snapshot via MCP schema...",
            },
        )
        await asyncio.sleep(0.15)
        tier_checks = await asyncio.gather(
            *(invoke_mcp_tool("grade_source_authority", {"url": s["url"]}) for s in scenario.sources)
        )
        mcp_calls = len(tier_checks)
        researcher_detail = (
            f"[Demo Replay] Loaded {len(scenario.sources)} curated sources and graded tiers via {mcp_calls} MCP calls."
        )
        steps.append(
            AgentStep(agent="Web Researcher Agent (MCP)", status="done", detail=researcher_detail)
        )
        yield (
            "stage",
            {
                "stage": "researcher",
                "status": "done",
                "mcp_tool": "grade_source_authority",
                "detail": researcher_detail,
            },
        )

        yield (
            "stage",
            {
                "stage": "verifier",
                "status": "running",
                "mcp_tool": None,
                "detail": "[Demo Replay] Cross-checking source tiers and conflict callouts...",
            },
        )
        await asyncio.sleep(0.15)
        # Unified single-source conflict counter & provenance grounding audit.
        conflict_count = _count_conflicts(scenario.report_markdown)
        citation_audit = _audit_citations(scenario.report_markdown, len(scenario.sources))
        verifier_detail = (
            f"[Demo Replay] Completed conflict-auditing report ({conflict_count} conflict signal(s) flagged; "
            f"{len(citation_audit['cited_ids'])}/{len(scenario.sources)} sources cited)."
        )
        steps.append(
            AgentStep(agent="Verifier & Synthesizer", status="done", detail=verifier_detail)
        )
        yield (
            "stage",
            {"stage": "verifier", "status": "done", "mcp_tool": None, "detail": verifier_detail},
        )

        report = ResearchReport(
            topic=topic,
            provider="demo",
            mode="demo_replay",
            intent_summary=scenario.intent_summary,
            queries=scenario.queries,
            sources=scenario.sources,
            report_markdown=scenario.report_markdown,
            conflict_count=conflict_count,
            mcp_calls=mcp_calls,
            steps=steps,
            citation_audit=citation_audit,
            token_usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        )
        yield ("final_report", asdict(report))

    async def _plan_queries(self, topic: str) -> dict[str, Any]:
        raw = await self.llm.generate(
            system_prompt=PLANNER_SYSTEM_PROMPT,
            user_prompt=f"Topic: {topic}",
            temperature=0.2,
        )
        try:
            start = raw.find("{")
            end = raw.rfind("}") + 1
            if start != -1 and end > start:
                parsed = json.loads(raw[start:end])
                raw_queries = parsed.get("queries", [])
                normalized = []
                for idx, item in enumerate(raw_queries[:3], start=1):
                    if isinstance(item, dict) and item.get("query"):
                        normalized.append(
                            {
                                "id": str(item.get("id", f"Q{idx}")),
                                "angle": str(item.get("angle", "General")),
                                "query": str(item["query"]).strip(),
                            }
                        )
                if normalized:
                    return {
                        "intent_summary": str(parsed.get("intent_summary", topic)),
                        "queries": normalized,
                    }
        except Exception:
            pass

        return {
            "intent_summary": topic,
            "queries": [
                {"id": "Q1", "angle": "Primary/Official", "query": f"{topic} official guideline"},
                {"id": "Q2", "angle": "Counter-Evidence/Nuance", "query": f"{topic} discrepancy"},
            ],
        }

    async def _synthesize(
        self,
        topic: str,
        pages: list[PageContent],
        source_tiers: dict[str, str],
    ) -> str:
        has_full_body = any(
            not p.text.startswith("[Search snippet only]") and len(p.text.strip()) >= 120
            for p in pages
        )
        has_substantive_snippet = any(
            len(p.text.removeprefix("[Search snippet only]").strip()) >= 100
            and not p.text.removeprefix("[Search snippet only]").strip().startswith(p.title.strip())
            for p in pages
            if p.text.startswith("[Search snippet only]")
        )
        entity_terms = extract_entity_terms(topic)
        has_entity_match = any(_is_relevant_page(p, entity_terms) for p in pages)
        if not pages or not has_entity_match or (not has_full_body and not has_substantive_snippet):
            # Avoid spending thousands of LLM tokens fabricating a long template around empty/title-only evidence.
            log_lines = (
                "\n".join(
                    f"- **[{idx}]** {p.title} — *{source_tiers.get(p.url) or evaluate_source_tier(p.url)}* — {p.url}"
                    for idx, p in enumerate(pages, start=1)
                )
                or "- *(No readable primary or authoritative pages could be retrieved.)*"
            )
            marker = " [1]" if pages else ""
            return (
                "## Executive Verdict\n"
                f"**Unverified / Insufficient Evidence (Low Confidence):** Live retrieval did not return "
                f"substantive readable body text to verify `{topic}`{marker}. Synthesis skipped to avoid "
                "spending tokens on ungrounded prose.\n\n"
                "## Multi-Source Verification Matrix\n"
                "| Claim / Key Dimension | Verified Finding | Agreement Status | Confidence | Sources |\n"
                "| :--- | :--- | :--- | :--- | :--- |\n"
                f"| Claim Verification | No substantive body text retrieved | ❓ Unverified | Low | {'[1]' if pages else '—'} |\n\n"
                "## Conflict & Risk Callouts\n"
                "- No material factual conflicts detected across retrieved sources (insufficient evidence to compare).\n\n"
                "## Actionable Follow-up Recommendations\n"
                "- Supply direct Tier 1/Tier 2 seed URLs (e.g. `hkma.gov.hk`, `sfc.hk`, `gov.hk`, `sec.gov`) or configure `TAVILY_API_KEY` for API-backed live search.\n\n"
                f"## Source Provenance Log\n{log_lines}"
            )

        evidence = "\n\n---\n\n".join(
            f"[{idx}] {p.title} ({source_tiers.get(p.url) or evaluate_source_tier(p.url)}) — {p.url}\n"
            f"{_extract_relevant_excerpt(p.text, topic, max_chars=1800)}"
            for idx, p in enumerate(pages, start=1)
        )
        return await self.llm.generate(
            system_prompt=VERIFIER_SYSTEM_PROMPT,
            user_prompt=f"Topic: {topic}\n\nRetrieved Evidence:\n{evidence}",
            temperature=0.2,
            max_tokens=650,
        )

    async def _repair_citations(
        self,
        topic: str,
        draft_md: str,
        pages: list[PageContent],
        source_tiers: dict[str, str],
        audit: dict[str, Any],
    ) -> str:
        """One targeted pass to remove out-of-range refs or add missing inline [1]..[N] citations."""
        catalog = "\n".join(
            f"[{idx}] {p.title} ({source_tiers.get(p.url) or evaluate_source_tier(p.url)}) — {p.url}"
            for idx, p in enumerate(pages, start=1)
        )
        issue = (
            f"out-of-range citations {audit['out_of_range_ids']}"
            if audit["out_of_range_ids"]
            else "missing inline citations"
        )
        return await self.llm.generate(
            system_prompt=(
                "You are a citation auditor. Rewrite the draft report preserving its exact structure "
                "(including `## Multi-Source Verification Matrix`), fixing ONLY inline citation markers "
                f"so every factual claim cites ONLY valid IDs in [1]..[{len(pages)}]. Remove or re-ground "
                "unsupported claims as Unverified. Never invent source IDs."
            ),
            user_prompt=(
                f"Topic: {topic}\nDetected issue: {issue}\n\n"
                f"Valid Sources:\n{catalog}\n\nDraft Report:\n{draft_md}"
            ),
            temperature=0.0,
        )
