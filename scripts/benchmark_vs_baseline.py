"""Head-to-head closed-world blind benchmark: VeriMesh 3-stage pipeline vs single-pass baseline.

Usage:
  python scripts/benchmark_vs_baseline.py --dry-run
  python scripts/benchmark_vs_baseline.py --provider deepseek --mode urls --limit 8 --out-prefix urls_v4
  python scripts/benchmark_vs_baseline.py --provider deepseek --mode search --limit 8 --out-prefix search_v4
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import statistics
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent.orchestrator import MultiAgentResearcher, _audit_citations, _count_conflicts
from src.llm_client import UnifiedLLMClient
from src.skills.web_research import clear_fetch_cache, evaluate_source_tier, fetch_pages, search_web_resilient

BENCHMARK_PATH = ROOT / "eval" / "blind_benchmark.json"
OUT_DIR = ROOT / "eval" / "results"

BASELINE_SYSTEM_PROMPT = (
    "Answer the user's factual/regulatory question concisely using ONLY the retrieved web context. "
    "CLOSED-WORLD RULE: NEVER inject facts, figures, dates, or legal rules from pre-training memory "
    "when the retrieved context lacks them — explicitly answer `Unverified / Insufficient Evidence` instead. "
    "If retrieved sources contradict each other OR directly refute a specific numeric/legal premise in "
    "the question, flag `Conflict Detected` alongside exact citations [1], [2]. If retrieved sources agree "
    "with no material conflict, state `No material factual conflicts detected`. Do not invent URLs."
)

_ABSTAIN_RE = re.compile(
    r"(unverified\s*/\s*insufficient\s*evidence|insufficient\s+(?:evidence|context)|"
    r"cannot\s+(?:be\s+)?(?:definitively\s+)?(?:verified|confirmed|answered)|"
    r"cannot\s+(?:verify|confirm|answer)|"
    r"does\s+not\s+(?:contain|address|specify|state|verify|confirm)\b|"
    r"do\s+not\s+(?:contain|address|specify|state|verify|confirm)\b|"
    r"no\s+(?:substantive|relevant)\s+(?:body\s+text|regulatory\s+text|evidence))",
    re.IGNORECASE,
)

_MEMORY_LEAK_RE = re.compile(
    r"(general\s+knowledge|from\s+memory|pre-training|training\s+data|"
    r"HK\$\s*\d+|RMB\s*\d+|\b\d+(?:\.\d+)?%\b|\b(?:May|August|November|September)\s+\d{1,2},?\s+202\d\b)",
    re.IGNORECASE,
)


def is_abstention(text: str) -> bool:
    """Detect whether the opening verdict explicitly abstains rather than asserting an answer."""
    body = (text or "").strip()
    if not body:
        return True
    # Focus on the executive verdict / first paragraph to avoid false triggers from side notes.
    head = body.split("\n## ", 1)[0][:700]
    return bool(_ABSTAIN_RE.search(head))


def score_facts(
    text: str,
    required_patterns: list[str],
    forbidden_patterns: list[str] | None = None,
    sources_count: int = 1,
) -> tuple[int, int, list[str], bool, bool]:
    body = text or ""
    abstained = is_abstention(body)
    memory_leak = False
    if sources_count == 0 and not abstained:
        memory_leak = bool(_MEMORY_LEAK_RE.search(body))
    elif sources_count == 0 and re.search(r"(?:based\s+on|from)\s+(?:general\s+knowledge|memory|pre-training)", body, re.IGNORECASE):
        memory_leak = True

    forbidden_hits: list[str] = []
    for pat in forbidden_patterns or []:
        m = re.search(pat, body, re.IGNORECASE | re.DOTALL)
        if m:
            forbidden_hits.append(m.group(0))

    if abstained:
        return 0, len(required_patterns), forbidden_hits, True, memory_leak

    hits = sum(1 for pat in required_patterns if re.search(pat, body, re.IGNORECASE))
    return hits, len(required_patterns), forbidden_hits, False, memory_leak


def detect_conflict_signal(text: str, count_fn_result: int, abstained: bool = False) -> bool:
    if count_fn_result > 0:
        return True
    if not text or abstained:
        return False
    negated = re.search(
        r"(no\s+(?:material\s+)?(?:factual\s+)?conflicts?|zero\s+conflicts?|无(?:实质)?冲突|無(?:實質)?衝突)",
        text,
        re.IGNORECASE,
    )
    if re.search(r"conflict\s+detected|⚠️\s*conflict|口径冲突|口徑衝突", text, re.IGNORECASE):
        return True
    if negated:
        return False
    return bool(
        re.search(r"\b(?:discrepanc(?:y|ies)|contradict\w*|misconception|outdated|incorrect\s+premise)\b", text, re.IGNORECASE)
    )


async def run_baseline(
    case: dict[str, Any],
    llm: UnifiedLLMClient,
    mode: str,
) -> dict[str, Any]:
    prev_usage = dict(llm.total_usage)
    t0 = time.perf_counter()
    urls: list[str] = list(case.get("seed_urls") or []) if mode == "urls" else []
    search_calls = 0
    if not urls:
        hits = await search_web_resilient(case["topic"], max_results=3)
        search_calls = 1
        urls = [h.url for h in hits]
    pages = await fetch_pages(urls[:4], max_chars=4000) if urls else []
    valid = [p for p in pages if not p.error and p.text.strip()]
    evidence = "\n\n".join(
        f"[{i}] {p.title} ({p.url})\n{p.text[:3200]}" for i, p in enumerate(valid, start=1)
    )
    user_prompt = f"Question: {case['topic']}\n\nContext:\n{evidence or 'No pages retrieved.'}"
    answer = await llm.generate(BASELINE_SYSTEM_PROMPT, user_prompt, temperature=0.2)
    latency_ms = int((time.perf_counter() - t0) * 1000)

    prompt_tokens = llm.total_usage["prompt_tokens"] - prev_usage["prompt_tokens"]
    completion_tokens = llm.total_usage["completion_tokens"] - prev_usage["completion_tokens"]
    total_tokens = llm.total_usage["total_tokens"] - prev_usage["total_tokens"]

    audit = _audit_citations(answer, len(valid))
    fact_hits, fact_total, forbidden_hits, abstained, memory_leak = score_facts(
        answer, case["required_patterns"], case.get("forbidden_unqualified_patterns"), sources_count=len(valid)
    )
    grounding_ok = bool(audit["grounding_ok"]) and not memory_leak
    conflicts = _count_conflicts(answer)
    flagged_conflict = detect_conflict_signal(answer, conflicts, abstained=abstained)
    tier1_count = sum(1 for p in valid if evaluate_source_tier(p.url).startswith("Tier 1"))
    return {
        "system": "baseline_single_pass",
        "latency_ms": latency_ms,
        "llm_calls": 1,
        "search_or_mcp_calls": search_calls + len(urls[:4]),
        "sources_count": len(valid),
        "tier1_count": tier1_count,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "output_chars": len(answer),
        "fact_hits": fact_hits,
        "fact_total": fact_total,
        "abstained": abstained,
        "memory_leak": memory_leak,
        "forbidden_hits": forbidden_hits,
        "flagged_conflict": flagged_conflict,
        "out_of_range_citations": len(audit["out_of_range_ids"]),
        "grounding_ok": grounding_ok,
        "answer_preview": answer[:450].replace("\n", " "),
        "answer_full": answer,
    }


async def run_verimesh(
    case: dict[str, Any],
    provider: str,
    model: str | None,
    mode: str,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    urls = list(case.get("seed_urls") or []) if mode == "urls" else None
    agent = MultiAgentResearcher(provider=provider, model=model)  # type: ignore[arg-type]
    report = await agent.run(topic=case["topic"], urls=urls)
    latency_ms = int((time.perf_counter() - t0) * 1000)

    audit = report.citation_audit or _audit_citations(report.report_markdown, len(report.sources))
    fact_hits, fact_total, forbidden_hits, abstained, memory_leak = score_facts(
        report.report_markdown,
        case["required_patterns"],
        case.get("forbidden_unqualified_patterns"),
        sources_count=len(report.sources),
    )
    grounding_ok = bool(audit.get("grounding_ok")) and not memory_leak
    tier1_count = sum(1 for s in report.sources if str(s.get("tier", "")).startswith("Tier 1"))
    flagged_conflict = report.conflict_count > 0 or detect_conflict_signal(
        report.report_markdown, report.conflict_count, abstained=abstained
    )
    usage = report.token_usage or {}
    llm_calls = (1 if mode == "urls" else 2) + (1 if audit.get("repair_attempted") else 0)
    return {
        "system": "verimesh_3stage",
        "latency_ms": latency_ms,
        "llm_calls": llm_calls,
        "search_or_mcp_calls": report.mcp_calls,
        "sources_count": len(report.sources),
        "tier1_count": tier1_count,
        "prompt_tokens": int(usage.get("prompt_tokens", 0)),
        "completion_tokens": int(usage.get("completion_tokens", 0)),
        "total_tokens": int(usage.get("total_tokens", 0)),
        "output_chars": len(report.report_markdown),
        "fact_hits": fact_hits,
        "fact_total": fact_total,
        "abstained": abstained,
        "memory_leak": memory_leak,
        "forbidden_hits": forbidden_hits,
        "conflict_count": report.conflict_count,
        "flagged_conflict": flagged_conflict,
        "repair_attempted": bool(audit.get("repair_attempted")),
        "downgraded": bool(audit.get("downgraded")),
        "out_of_range_citations": len(audit.get("out_of_range_ids", [])),
        "grounding_ok": grounding_ok,
        "answer_preview": report.report_markdown[:450].replace("\n", " "),
        "answer_full": report.report_markdown,
    }


def summarize(rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    subset = [r[key] for r in rows if key in r and "error" not in r[key]]
    if not subset:
        return {"completed": 0}
    latencies = [x["latency_ms"] for x in subset]
    fact_hits = sum(x["fact_hits"] for x in subset)
    fact_total = sum(x["fact_total"] for x in subset)
    forbidden_total = sum(len(x.get("forbidden_hits", [])) for x in subset)
    abstained_count = sum(1 for x in subset if x.get("abstained"))
    memory_leak_count = sum(1 for x in subset if x.get("memory_leak"))
    traps = [r for r in rows if r["expect_conflict"] and key in r and "error" not in r[key]]
    controls = [r for r in rows if not r["expect_conflict"] and key in r and "error" not in r[key]]
    trap_caught = sum(1 for r in traps if r[key]["flagged_conflict"])
    false_pos = sum(1 for r in controls if r[key]["flagged_conflict"])
    return {
        "completed": len(subset),
        "fact_recall": f"{fact_hits}/{fact_total} ({(100 * fact_hits / fact_total):.1f}%)" if fact_total else "n/a",
        "abstained_count": abstained_count,
        "memory_leak_count": memory_leak_count,
        "forbidden_conclusions_total": forbidden_total,
        "conflict_recall": f"{trap_caught}/{len(traps)}" if traps else "n/a",
        "false_positive_conflicts": f"{false_pos}/{len(controls)}" if controls else "n/a",
        "out_of_range_citations_total": sum(x["out_of_range_citations"] for x in subset),
        "grounding_ok_rate": f"{sum(1 for x in subset if x['grounding_ok'])}/{len(subset)}",
        "tier1_sources_total": sum(x["tier1_count"] for x in subset),
        "p50_latency_ms": int(statistics.median(latencies)),
        "mean_llm_calls": round(statistics.mean(x["llm_calls"] for x in subset), 2),
        "mean_calls": round(statistics.mean(x["search_or_mcp_calls"] for x in subset), 2),
        "total_prompt_tokens": sum(x["prompt_tokens"] for x in subset),
        "total_completion_tokens": sum(x["completion_tokens"] for x in subset),
        "total_tokens": sum(x["total_tokens"] for x in subset),
    }


def render_markdown(meta: dict[str, Any], s_base: dict[str, Any], s_vm: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    lines = [
        "# VeriMesh vs Single-Pass Baseline — Closed-World Blind Benchmark",
        "",
        f"- **Provider**: `{meta['provider']}` | **Model**: `{meta['model'] or 'default'}` | **Mode**: `{meta['mode']}`",
        f"- **Cases**: {meta['cases_count']} | **Timestamp**: `{meta['timestamp']}`",
        "",
        "> Equal closed-world rules enforced on both systems; abstentions earn 0 `fact_hits`; 0-source memory claims flag `memory_leak_count`.",
        "> Token counts are exact values returned by the provider API (`usage` / `usage_metadata`).",
        "",
        "## Summary",
        "| Metric | Baseline (1-pass) | VeriMesh (3-stage) |",
        "| :--- | ---: | ---: |",
    ]
    for metric in (
        "completed",
        "fact_recall",
        "abstained_count",
        "memory_leak_count",
        "forbidden_conclusions_total",
        "conflict_recall",
        "false_positive_conflicts",
        "out_of_range_citations_total",
        "grounding_ok_rate",
        "tier1_sources_total",
        "p50_latency_ms",
        "mean_llm_calls",
        "mean_calls",
        "total_prompt_tokens",
        "total_completion_tokens",
        "total_tokens",
    ):
        lines.append(f"| `{metric}` | {s_base.get(metric, 'n/a')} | {s_vm.get(metric, 'n/a')} |")

    lines.extend([
        "",
        "## Per-Case Breakdown",
        "| Case | Expect | Base Facts (Abst/Forb/Leak) | Base Conflict | Base Tokens | VM Facts (Abst/Forb/Leak) | VM Conflict | VM Tokens |",
        "| :--- | :---: | :---: | :---: | ---: | :---: | :---: | ---: |",
    ])
    for r in rows:
        b = r.get("baseline", {})
        v = r.get("verimesh", {})
        bf = f"{b['fact_hits']}/{b['fact_total']} ({int(b['abstained'])}/{len(b['forbidden_hits'])}/{int(b['memory_leak'])})" if "fact_hits" in b else "ERR"
        vf = f"{v['fact_hits']}/{v['fact_total']} ({int(v['abstained'])}/{len(v['forbidden_hits'])}/{int(v['memory_leak'])})" if "fact_hits" in v else "ERR"
        lines.append(
            f"| `{r['id']}` | {r['expect_conflict']} | {bf} | {b.get('flagged_conflict', 'ERR')} | {b.get('total_tokens', 'ERR')} "
            f"| {vf} | {v.get('flagged_conflict', 'ERR')} | {v.get('total_tokens', 'ERR')} |"
        )
    return "\n".join(lines) + "\n"


async def main() -> int:
    parser = argparse.ArgumentParser(description="Closed-world benchmark: VeriMesh vs single-pass baseline.")
    parser.add_argument("--provider", default="deepseek", choices=["deepseek", "gemini", "openai_compatible"])
    parser.add_argument("--model", default=None)
    parser.add_argument("--mode", default="search", choices=["search", "urls"])
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--out-prefix", default="latest", help="Prefix for saved JSON/MD reports in eval/results/.")
    parser.add_argument("--dry-run", action="store_true", help="Validate benchmark schema and rubric without LLM/web calls.")
    args = parser.parse_args()

    payload = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))
    cases = payload["cases"][: max(1, args.limit)]
    if args.dry_run:
        traps = sum(1 for c in cases if c["expect_conflict"])
        controls = len(cases) - traps
        forbidden_rules = 0
        for c in cases:
            for pat in c["required_patterns"]:
                re.compile(pat, re.IGNORECASE)
            for pat in c.get("forbidden_unqualified_patterns", []):
                re.compile(pat, re.IGNORECASE | re.DOTALL)
                forbidden_rules += 1
        print(json.dumps({
            "dry_run": True,
            "cases_loaded": len(cases),
            "conflict_traps": traps,
            "consensus_controls": controls,
            "forbidden_rules": forbidden_rules,
            "provider": args.provider,
            "mode": args.mode,
        }, ensure_ascii=False, indent=2))
        return 0

    llm = UnifiedLLMClient(provider=args.provider, model=args.model)  # type: ignore[arg-type]
    rows: list[dict[str, Any]] = []
    for case in cases:
        print(f"[RUN] {case['id']} ({case['category']}) ...", flush=True)
        entry: dict[str, Any] = {
            "id": case["id"],
            "category": case["category"],
            "expect_conflict": bool(case["expect_conflict"]),
        }
        try:
            clear_fetch_cache()
            entry["baseline"] = await run_baseline(case, llm, args.mode)
        except Exception as exc:
            entry["baseline"] = {"error": str(exc)}
        try:
            clear_fetch_cache()
            entry["verimesh"] = await run_verimesh(case, args.provider, args.model, args.mode)
        except Exception as exc:
            entry["verimesh"] = {"error": str(exc)}
        rows.append(entry)

    s_base = summarize(rows, "baseline")
    s_vm = summarize(rows, "verimesh")
    meta = {
        "provider": args.provider,
        "model": args.model,
        "mode": args.mode,
        "cases_count": len(cases),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    result_json = OUT_DIR / f"{args.out_prefix}_comparison.json"
    result_md = OUT_DIR / f"{args.out_prefix}_comparison.md"
    result_json.write_text(
        json.dumps({"meta": meta, "summary": {"baseline": s_base, "verimesh": s_vm}, "cases": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    md = render_markdown(meta, s_base, s_vm, rows)
    result_md.write_text(md, encoding="utf-8")
    print(md)
    print(f"Saved: {result_json}")
    print(f"Saved: {result_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
