# VeriMesh (溯源智核) — JetBrains Air / Junie Engineering Guidelines

## Project Context
**VeriMesh** is a Conflict-Auditing & Provenance-First Multi-Agent System for Hong Kong & cross-border financial regulatory intelligence, submitted to:
1. **Hong Kong AI Agents Challenge (「智赋香江」AI 智能体应用大赛)** — Application ID: `AC-BF-1054` (Finance & Business Track, Scenario 1: Information Analysis & Rapid Decision-Making).
2. **Devpost: Open Agentic Web Challenge** — Worldwide Agentic Web MVP Profile 0.3 compliant site (`/agent-manifest.json`, `/verimesh.network.json`, `/links.json`, `/SKILL.md`).

## Non-Negotiable Security & Compliance Rules
1. **ZERO Secret Leakage**: NEVER commit `.env`, API keys, or visitor BYOK credentials. Never write user-supplied API keys into logs, prompts, SSE traces, or exported reports.
2. **Official Docs Exclusion**: Keep `docs/*.pdf` ignored in `.gitignore` (do not commit competition handbook PDFs or large binaries).
3. **SSRF Protection**: Every outbound web fetch must pass `is_safe_public_url()` in `src/skills/web_research.py` (blocking loopback, link-local `169.254.x.x`, private networks, and non-HTTP/HTTPS schemes).
4. **Open Agentic Web Profile 0.3 Compliance**:
   - Preserve CORS (`Access-Control-Allow-Origin: *`) on `/agent-manifest.json`, `/.well-known/agent.json`, `/verimesh.network.json`, `/links.json`, `/SKILL.md`, and `/api/health`.
   - Maintain `peer_policy.mode = "closed"` by default and browser-side BYOK isolation.
   - Keep the zero-quota deterministic Demo Replay Sandbox (`provider="demo"`) working for all 3 Hong Kong regulatory conflict cases (HKMA Stablecoins Ordinance Cap. 656, New CIES 2025–2026 updates, GBA Wealth Management Connect 2.0).

## Architecture Overview
- `src/app.py` (re-exported by root `app.py`): FastAPI backend, SSE `/api/verify/stream`, `/api/research`, `/api/demo-cases`, and Open Agentic Web manifest endpoints.
- `src/agent/orchestrator.py`: 3-stage pipeline (`Planner` -> `Web Researcher (MCP)` -> `Verifier & Synthesizer`) with Tier 1–3 authority grading and explicit `Consensus / Conflict` matrix generation.
- `src/mcp_server.py`: Reusable MCP server exposing `grade_source_authority` and web research tools.
- `src/skills/web_research.py`: SSRF-safe web search, extraction, and authority tiering.
- `static/index.html`: Bilingual (EN / ZH) glass-box verification UI with interactive citation highlighting and BYOK provider switcher.
- `tests/test_verimesh.py`: Automated `unittest` suite covering manifests, CORS, SSRF guard, MCP tools, demo replay, and SSE streaming.

## Verification Checklist
Before finishing any task or commit, always run:
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
Ensure all tests pass with zero regressions and `git status` contains no `.env` or secret files.
