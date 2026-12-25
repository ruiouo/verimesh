# VeriMesh — Multi-Source Verification & Conflict-Auditing Agent

> **Challenge:** Open Agentic Web Challenge (Cognizant)
> **Live Demo:** https://verimesh.onrender.com/
> **Open-Source Repo:** https://github.com/ruiouo/verimesh
> **License:** MIT

## Inspiration
In high-stakes domains like cross-border finance and regulation, different sources routinely cite conflicting figures for different licensing regimes (e.g., HK$5M for SFC Virtual Asset Trading Platforms vs. HK$25M for HKMA-licensed stablecoin issuers). Traditional single-pass LLM summaries risk blending those distinct scopes together without surfacing provenance.

## What It Does
VeriMesh is an open, inspectable **multi-source verification & conflict-auditing agent** built on FastAPI, MCP (Model Context Protocol), and the **Open Agentic Web (Profile 0.3)** specification:

1. **Three-Stage Verification Pipeline:**
   - **Planner** decomposes a claim into orthogonal verification questions.
   - **Web Researcher (MCP)** retrieves evidence and grades source authority (`Tier 1 Official` / `Tier 2 Financial & Institutional` / `Tier 3 Web`).
   - **Verifier & Synthesizer** audits findings side-by-side (`Conflict` vs. `Consensus`) instead of hiding discrepancies.
2. **Inline Provenance Citations:** Clicking any inline badge (e.g., `[1]`) scrolls directly to and highlights the corresponding graded source card.
3. **Audit-Ready Exports & Multilingual UI:** One-click `.md` and `.json` report export with preserved citations, supporting **English, Simplified Chinese, and Traditional Chinese (HK)**.
4. **Open Agentic Web Discovery & BYOK:** Exposes `/agent-manifest.json`, `/.well-known/agent.json`, `/verimesh.network.json`, `/links.json`, `/SKILL.md`, and `POST /api/v1/agent/invoke`, while supporting Bring-Your-Own-Key (BYOK) routing alongside a zero-quota **Demo Replay** sandbox.
5. **Security & Provenance Hardening:** Enforces strict hostname-verified authority grading (anti-spoofing), SSRF guards (including IPv4-mapped IPv6 and CGNAT blocking across redirects) with a 2 MiB streaming response cap, bounded `pypdf` extraction + `<main>`-scoped Tier 1 PDF/sub-page drilldown, XSS-safe link rendering, matrix-column conflict counting, citation grounding repair/downgrade banners (`citation_audit.grounding_ok`), and exact API `token_usage` reporting.

## Verified Blind Benchmark (Closed-World, `deepseek-chat`)
On 8 Hong Kong regulatory cases (5 conflict traps + 3 consensus controls, `eval/blind_benchmark.json`) with identical Tier 1 seed URLs, equal closed-world rules, and cold fetch cache (`eval/results/perf_urls_comparison.md`):
- **Fact recall:** `12/16 (75.0%)` vs. `4/16 (25.0%)` for a single-pass baseline (`25` vs. `9` Tier 1 sources fetched via automatic FAQ + PDF drilldown).
- **Reliability & grounding:** `8/8` `grounding_ok`, `0` out-of-range citations, `0` memory leaks, `0/3` false-positive conflicts, and `3/5` conflict recall (vs. `1/5`).
- **Cost & latency trade-off:** `7.19s` cold p50 (`3.14s` warm cache on `new_cies`, `3.25×` speedup from 15-min TTL LRU + keep-alive pooling) vs. `2.53s` baseline; `21,374` total tokens vs. `8,140`, or **`1,781` tokens per verified fact** (vs. `2,035` baseline).
- **Open-web search mode (`TAVILY_API_KEY` enabled, `eval/results/search_tavily_comparison.md`):** Pulls **`32` vs. `2` Tier 1 official sources/PDFs** (`14/16 = 87.5%` vs. `13/16 = 81.2%` fact recall, `2/5` vs. `1/5` conflict recall, `0` forbidden/out-of-range/memory leaks, `8/8` `grounding_ok`, `13.4s` vs. `9.7s` p50, `40,240` vs. `12,380` tokens). Note: the 2 automated `false_positive_conflicts` reflected genuine cross-document discrepancies (2-year vs. 6-month New CIES look-back across 2023 press release vs. updated Scheme Rules PDF; 2021 `0.13%` IRD page vs. 2023 `0.1%` Tier 3 articles). Without `TAVILY_API_KEY`, free scraping in bot-challenged regions returns `0` Tier 1 direct URLs (`search_v5`: `3/16` vs. `0/16`, `0` memory leaks, `8/8` grounding OK).

## Demo Transparency & Accessibility Note
- **Language / No AI Voiceover:** I am an independent developer from China and am not fluent in spoken English. To strictly respect the challenge's rule against AI-generated voiceovers, this demo video (**`VeriMesh_Demo_Devpost_EN_NoVoice_v2.mp4`**) contains **no AI narration** and uses clear burned-in English captions throughout the live walkthrough.
- **Demo Replay Mode:** The submitted video showcases VeriMesh in **Demo Replay** mode using curated regulatory evidence snapshots recorded on the updated local build (all UI/stats fixes pushed to GitHub commit `7183505`).

## Built With
Python, FastAPI, Model Context Protocol (MCP), Open Agentic Web Profile 0.3, HTML/CSS/JS, BYOK LLM Routing (DeepSeek / Gemini / OpenAI-Compatible), Render, GitHub.
