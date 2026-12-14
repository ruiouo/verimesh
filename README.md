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
**Dual-Track Standard:** Open Agentic Web (Profile 0.3) + Model Context Protocol (`MCPServer` / `mcp>=2.0`)

## Architecture (`Planner → MCP Researcher → Verifier`)
1. **Planner Agent** (`src/agent/orchestrator.py`): Decomposes financial/regulatory claims into 2–3 orthogonal verification queries (Primary/Official, Quantitative/Latest, Counter-Evidence).
2. **Web Researcher Agent (MCP)** (`src/mcp_server.py`, `src/skills/web_research.py`): Executes `web_search`, `fetch_webpage`, and `grade_source_authority` directly through the MCP tool layer (`MCPServer.call_tool`), with DuckDuckGo HTML/Lite/Wikipedia fallbacks.
3. **Verifier & Synthesizer Agent**: Enforces closed-world grounding, grades Tier 1/2/3 credibility, flags factual discrepancies (`⚠️ Conflict Detected`), and emits cited Markdown with actionable follow-up recommendations.

## Open Agentic Web & BYOK Support
- **Discovery Manifests:** `GET /agent-manifest.json` and `GET /.well-known/agent.json` (CORS enabled).
- **BYOK LLM Routing:** Supports `demo` (zero-quota curated replay), `deepseek`, `gemini`, and `openai_compatible` (compatible with SCNet.AI MaaS, OpenRouter, etc.) via `.env` or per-request `POST /api/verify/stream` / `POST /api/research`.

## Quick Start
```powershell
cd E:\03_Projects\VeriMesh
.venv\Scripts\python.exe -m uvicorn src.app:app --reload --port 8000
```
Open `http://127.0.0.1:8000` in your browser.

## Run Automated Tests
```powershell
cd E:\03_Projects\VeriMesh
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Run Standalone MCP Server
```powershell
cd E:\03_Projects\VeriMesh
.venv\Scripts\python.exe -m src.mcp_server
```
