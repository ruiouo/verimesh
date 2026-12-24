"""3-stage Multi-Agent Verification Pipeline (VeriMesh): Planner -> Web Researcher (MCP) -> Verifier & Synthesizer."""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass, field
from typing import Any

from src.demo_cases import match_demo_scenario
from src.llm_client import Provider, UnifiedLLMClient
from src.mcp_server import invoke_mcp_tool
from src.skills.web_research import PageContent, evaluate_source_tier, is_news_redirect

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
When two or more sources disagree on a number, date, requirement, or interpretation:
1. Do NOT average them or silently pick one.
2. Flag the claim with `⚠️ Conflict Detected`.
3. Present both claims side-by-side with their respective citations and Source Tiers, then explain which source carries higher authority (or whether the discrepancy is caused by different publication dates).

# Required Output Structure (Clean Markdown)
## Executive Verdict
A 2-3 sentence direct answer summarizing the verified core conclusion and overall confidence level (**High / Medium / Low**), with inline citations [1][2].

## Multi-Source Verification Matrix
| Claim / Key Dimension | Verified Finding | Agreement Status | Confidence | Sources |
| :--- | :--- | :--- | :--- | :--- |
| *(Core point 1)* | *(Concise fact with inline citation)* | ✅ Consensus / ⚠️ Conflict / ❓ Unverified | High / Med / Low | [1], [2] |

## Conflict & Risk Callouts
*(If conflicts exist, list each discrepancy explicitly with Source Tiers and likely cause. If all sources align, state: "No material factual conflicts detected across retrieved sources." and note any coverage gaps.)*

## Detailed Synthesis
Organized into 2-3 short analytical subsections explaining the verified evidence clearly with inline [1] references.

## Actionable Follow-up Recommendations
2-3 concrete due-diligence or compliance next steps (including items requiring manual legal/risk sign-off).

## Source Provenance Log
- **[1]** Title — *Tier X* — URL — *Key excerpt (1 concise verbatim sentence supporting the citation)*"""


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


_NEGATED_CONFLICT_RE = re.compile(
    r"(no\s+(?:material\s+)?(?:factual\s+)?conflicts?|zero\s+conflicts?|无(?:实质)?冲突|無(?:實質)?衝突)",
    re.IGNORECASE,
)


def _count_conflicts(report_markdown: str) -> int:
    """Count unique conflict signals without double-counting matrix + callout restatements."""
    lines = [line.strip() for line in (report_markdown or "").splitlines()]
    matrix_rows: list[str] = []
    has_table = False
    for line in lines:
        if not (line.startswith("|") and line.endswith("|")):
            if has_table:
                break
            continue
        cells = [c.strip() for c in line[1:-1].split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            if not has_table:
                has_table = True
            continue
        if has_table:
            matrix_rows.append(line)

    if has_table:
        count = 0
        for row in matrix_rows:
            if _NEGATED_CONFLICT_RE.search(row):
                continue
            if "⚠️" in row or re.search(r"\bconflict\b", row, re.IGNORECASE):
                count += 1
        return count

    return sum(
        1
        for line in lines
        if ("⚠️" in line or re.search(r"\bconflict\s+detected\b", line, re.IGNORECASE))
        and not _NEGATED_CONFLICT_RE.search(line)
    )


def _audit_citations(report_markdown: str, source_count: int) -> dict[str, Any]:
    """Audit inline numeric provenance markers [1]..[N] to detect out-of-range hallucinations."""
    cited = sorted({int(m) for m in re.findall(r"(?<!\[)\[(\d+)\](?!\()", report_markdown or "")})
    valid_ids = [cid for cid in cited if 1 <= cid <= source_count]
    out_of_range_ids = [cid for cid in cited if cid < 1 or cid > source_count]
    return {
        "source_count": source_count,
        "cited_ids": valid_ids,
        "out_of_range_ids": out_of_range_ids,
        "grounding_ok": len(out_of_range_ids) == 0 and (source_count == 0 or len(valid_ids) > 0),
    }


def _evidence(url: str, item: dict, hit: dict) -> PageContent | None:
    text = (item.get("text") or "").strip()
    final_url = item.get("url") or url
    redirect = is_news_redirect(url) or is_news_redirect(final_url)
    if not redirect and not item.get("error") and len(text) >= 80:
        return PageContent(final_url, item.get("title") or hit.get("title", ""), text)
    title = (hit.get("title") or "").strip()
    snippet = (hit.get("snippet") or "").strip()
    excerpt = "\n".join(dict.fromkeys(filter(None, (title, snippet))))
    if excerpt and excerpt != url:
        return PageContent(url, title or url, "[Search snippet only]\n" + excerpt)
    if not hit and text and not redirect and not item.get("error"):
        return PageContent(final_url, item.get("title", ""), text)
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

        # Stage 1: Planner Agent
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

        target_urls = discovered_urls[:6]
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
                *(invoke_mcp_tool("fetch_webpage", {"url": u, "max_chars": 5000}) for u in target_urls),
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
        verify_ms = int((time.perf_counter() - t2) * 1000)

        conflict_count = _count_conflicts(report_md)
        citation_audit = _audit_citations(report_md, len(valid_pages))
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
        if not pages:
            return await self.llm.generate(
                system_prompt=(
                    "You are the Chief Fact-Verifier in VeriMesh. No external web pages could be "
                    "retrieved. Explicitly state 'Unverified / Insufficient Evidence' because live "
                    "sources were unreachable, then outline what Tier 1/Tier 2 sources should be checked."
                ),
                user_prompt=f"Topic: {topic}",
                temperature=0.2,
            )

        evidence = "\n\n---\n\n".join(
            f"[{idx}] {p.title} ({source_tiers.get(p.url) or evaluate_source_tier(p.url)}) — {p.url}\n{p.text[:3200]}"
            for idx, p in enumerate(pages, start=1)
        )
        return await self.llm.generate(
            system_prompt=VERIFIER_SYSTEM_PROMPT,
            user_prompt=f"Topic: {topic}\n\nRetrieved Evidence:\n{evidence}",
            temperature=0.2,
        )
