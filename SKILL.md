---
name: verimesh-research-skill
description: Multi-source financial & regulatory verification, SSRF-hardened web extraction, strict domain authority grading (Tier 1–3), and conflict-auditing brief generation via MCP or Python API.
---

# VeriMesh Research & Conflict-Auditing Skill (`AC-BF-1054`)

## MCP Tools Exposed (`verimesh-research-mcp`)
1. `web_search(query, max_results=5)`: Resilient multi-engine public web search (DuckDuckGo HTML/Lite, Bing RSS, HK-localized Google News RSS, Wikipedia) returning titles, URLs, and snippets.
2. `fetch_webpage(url, max_chars=8000)`: SSRF-protected, stream-bounded (2 MiB cap) webpage and JSON extractor that strips scripts/navigation and preserves clean main text.
3. `grade_source_authority(url)`: Strict hostname-verified provenance classifier grading URLs into **Tier 1 (Official/Primary)**, **Tier 2 (Authoritative)**, or **Tier 3 (Secondary/Web)** with anti-spoofing protection.
4. `research_and_brief(topic, urls=None, provider="deepseek")`: End-to-end verification brief generator supporting `demo` (zero-quota curated Hong Kong regulatory replay), `deepseek`, `gemini`, and `openai_compatible` BYOK providers.

## Usage
Run as a standard stdio MCP server:
```bash
python -m src.mcp_server
```
