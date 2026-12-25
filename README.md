---
title: VeriMesh
emoji: 🔍
colorFrom: blue
colorTo: teal
sdk: docker
app_port: 7860
pinned: false
---

# VeriMesh (溯源智核) — Multi-Source Verification & Conflict-Auditing Agent

**Participant Reference:** `AC-BF-1054` (Hong Kong AI Agents Challenge 2026 — Finance & Business Track)  
**Dual-Track Standard:** Open Agentic Web (Profile 0.3) + Model Context Protocol (`MCPServer` / `mcp>=1.1.0`)

## Architecture (`Planner → MCP Researcher → Verifier`)
1. **Planner Agent** (`src/agent/orchestrator.py`): Decomposes financial/regulatory claims into 2–3 orthogonal verification queries (Primary/Official, Quantitative/Latest, Counter-Evidence). Skips redundant planning LLM calls when the user supplies seed URLs.
2. **Web Researcher Agent (MCP)** (`src/mcp_server.py`, `src/skills/web_research.py`): Executes `web_search` (optional `TAVILY_API_KEY` API search + DDG/Bing/Google News RSS/Wikipedia fallbacks with `cn.bing.com` hijack rejection and proportional entity-overlap filtering), `fetch_webpage` (keep-alive connection pooling, 15-min TTL LRU cache, `timeout=8s`, bounded 2 MiB HTML/JSON + `pypdf` extraction up to 60 pages + `<main>`-scoped same-domain link extraction), and `grade_source_authority` through `MCPServer.call_tool`. For Tier 1 regulatory portals missing concrete coverage/figures, drills 1 hop reserving **1 HTML FAQ/guide slot + 1 PDF slot** (and a 2nd PDF-only hop on resource index pages).
3. **Verifier & Synthesizer Agent**: Ranks evidence Tier 1 → 2 → 3 (max 2 URLs/domain), extracts sub-question slotted passage windows (`1,800` chars/page) from long statutory documents, caps completion length (`max_tokens=650`) for crisp non-repetitive auditing, flags conflicts against both peer sources and refuted user premises (`⚠️ Conflict`), short-circuits empty/irrelevant evidence without burning synthesis tokens, repairs out-of-range inline citations (1 pass, or prepends a downgrade banner), and reports exact API `token_usage`.

## Open Agentic Web & BYOK Support
- **Live Demo (Render):** `https://verimesh.onrender.com/`
- **Discovery Manifests:** `GET /agent-manifest.json`, `GET /.well-known/agent.json`, `GET /verimesh.network.json`, `GET /links.json`, and `GET /SKILL.md` (CORS enabled).
- **A2A Standardized Invocation:** `POST /api/v1/agent/invoke` (JSON or Markdown output with `tier_summary`), `GET /api/demo-cases`, and `GET /api/demo-cases/{case_id}`.
- **BYOK LLM Routing & Multilingual UI:** Supports `demo` (zero-quota curated replay), `deepseek`, `gemini`, and `openai_compatible` (compatible with SCNet.AI MaaS, OpenRouter, Mozilla Otari, etc.) via `.env` or browser `localStorage` BYOK, with instant **EN / 简中 / 繁中 (HK)** UI switching and Tier 1–3 breakdown badges.

## Security & Provenance Hardening
- **Strict Hostname Authority Grading:** `evaluate_source_tier()` parses exact hostnames (blocking query/subdomain spoofing like `evil-hkma.gov.hk.attacker.com`).
- **SSRF & OOM Protection:** Blocks private, loopback, link-local, CGNAT (`100.64.0.0/10`), unspecified (`::`), and IPv4-mapped IPv6 targets across redirects, with a 2 MiB streaming response cap.
- **Deterministic Citation Grounding Audit:** Automatically verifies every inline `[N]` citation against retrieved sources (`citation_audit.grounding_ok`) and unifies matrix conflict counting across Demo and Live modes.

## Closed-World Blind Benchmark (`deepseek-chat`, 8 HK Regulatory Cases)
Reproducible via `python scripts/benchmark_vs_baseline.py --provider deepseek --mode urls --limit 8 --out-prefix perf_urls` (or `--mode search --out-prefix search_tavily` with `TAVILY_API_KEY`; cache cleared before every case for fair cold measurement) against an equal closed-world single-pass baseline (`eval/blind_benchmark.json`: 5 conflict traps + 3 consensus controls). Full raw outputs live in `eval/results/perf_urls_comparison.json`, `eval/results/search_tavily_comparison.json`, and `eval/results/search_v5_comparison.json`.

| Metric (`urls` mode, cold, identical Tier 1 seed URLs) | Baseline (1-pass) | VeriMesh (3-stage + PDF drilldown) |
| :--- | ---: | ---: |
| `fact_recall` (automated rubric) | 4/16 (25.0%) | **12/16 (75.0%)** |
| `abstained_count` | 6/8 | **2/8** |
| `tier1_sources_total` | 9 | **25** |
| `conflict_recall` / `false_positive_conflicts` | 1/5 / 0/3 | **3/5 / 0/3** |
| `out_of_range_citations_total` / `memory_leak_count` | 0 / 0 | **0 / 0** |
| `grounding_ok_rate` | 8/8 | **8/8** |
| `p50_latency_ms` (cold; warm cache demo below) | 2,534 ms | **7,186 ms** (`-21.4%` vs `9,140 ms`) |
| `total_tokens` (exact API `usage`) | 8,140 | **21,374** (`-17.4%` vs `25,872`) |
| Tokens per verified fact (auto) | 2,035 | **1,781** |

- **Warm-cache repeat latency (`new_cies`, 15-min TTL LRU + keep-alive HTTP pool):** `10,188 ms` cold → **`3,137 ms` warm (`3.25×` faster)**.

| Metric (`search` mode, cold, with `TAVILY_API_KEY`) | Baseline (1-pass) | VeriMesh (3-stage + PDF drilldown) |
| :--- | ---: | ---: |
| `fact_recall` (automated rubric) | 13/16 (81.2%) | **14/16 (87.5%)** |
| `tier1_sources_total` | 2 | **32** |
| `conflict_recall` / `false_positive_conflicts` | 1/5 / 0/3 | **2/5 / 2/3*** |
| `out_of_range_citations_total` / `memory_leak_count` / `forbidden` | 0 / 0 / 0 | **0 / 0 / 0** |
| `grounding_ok_rate` | 8/8 | **8/8** |
| `p50_latency_ms` / `total_tokens` (exact API `usage`) | 9,688 ms / 12,380 | **13,412 ms / 40,240** |

*\*Manual audit notes (`search_tavily_comparison.json`):* In open-web search, VeriMesh pulled **16× more Tier 1 official sources/PDFs** (`32` vs `2`), costing `3.25×` tokens (`1.38×` p50 latency). The two automated `false_positive_conflicts` were genuine evidence discrepancies rather than hallucinations: `new_cies_total_consensus` flagged a real net-asset look-back change between a Dec 2023 press release (`2 years`) and the updated Scheme Rules PDF (`6 months`), and `stock_stamp_duty_buyer_seller` noted retrieved Tier 1 stopped at 2021's `0.13%` while Tier 3 cited 2023's `0.1%`. Conversely, `new_cies_residential_cap` answered correctly (`No — HK$10M cap`, `3/3` facts) but labeled the row `Consensus`, and `wmc2_dual_channel_quota` abstained rather than trusting a lone Tier 3 snippet.

> **Honest retrieval caveat (`search` mode without `TAVILY_API_KEY`):** In challenged networks where DuckDuckGo returns `202/403`, Bing redirects to `cn.bing.com` (rejected), and Google News RSS links are encrypted redirects, zero-key scraping yielded `0` Tier 1 direct URLs (`search_v5`: VeriMesh `3/16` vs Baseline `0/16`, `0` memory leaks, `8/8` grounding OK, `18,481` tokens). Configure `TAVILY_API_KEY` in `.env` for reliable open-web Tier 1 discovery.

## Quick Start
```bash
git clone https://github.com/ruiouo/verimesh.git
cd verimesh
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn src.app:app --reload --port 8000
```
Open `http://127.0.0.1:8000` in your browser.

## Run Automated Tests
```bash
python -m unittest discover -s tests -v
```

## Run Standalone MCP Server
```bash
python -m src.mcp_server
```
