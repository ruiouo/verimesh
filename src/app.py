"""FastAPI server for VeriMesh (溯源智核) — Open Agentic Web & Cyberport AI Agent Challenge."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AliasChoices, BaseModel, Field
from starlette.concurrency import run_in_threadpool

from src.agent.orchestrator import MultiAgentResearcher
from src.demo_cases import DEMO_SCENARIOS
from src.llm_client import LLMConfigError, Provider
from src.skills.web_research import is_safe_public_url

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="VeriMesh (溯源智核) — Multi-Source Verification Agent", version="0.3.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ResearchRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=2000, description="Claim or topic to verify")
    urls: list[str] = Field(default_factory=list, max_length=10, description="Optional seed URLs (max 10)")
    provider: Provider = Field(default="deepseek", description="deepseek | gemini | openai_compatible | demo")
    model: str | None = Field(default=None, max_length=128, description="Optional model override")
    api_key: str | None = Field(default=None, max_length=512, description="Optional BYOK API key (never logged)")
    base_url: str | None = Field(default=None, max_length=512, description="Optional OpenAI-compatible base URL (e.g. SCNet.AI)")


class AgentInvokeRequest(ResearchRequest):
    topic: str = Field(validation_alias=AliasChoices("query", "topic"), min_length=2, max_length=2000)
    provider: Provider = "demo"
    output_format: Literal["json", "markdown"] = "json"


def _build_manifest() -> dict:
    """Open Agentic Web (MVP Profile 0.3) discovery manifest for VeriMesh."""
    return {
        "spec_version": "0.3",
        "profile": "worldwide-agentic-web-mvp-0.3",
        "schema_version": "0.3.0",
        "wwaw_profile": "worldwide-agentic-web-mvp-0.3",
        "name": "VeriMesh (溯源智核)",
        "competition_reference": "AC-BF-1054",
        "track": "Assigned Challenge - Business & Finance",
        "site": {
            "name": "VeriMesh",
            "display_name": "VeriMesh (溯源智核) — Cross-Border Financial Fact-Verification Agent",
            "description": (
                "Conflict-auditing and provenance-first multi-agent system for Hong Kong & "
                "cross-border financial regulatory intelligence."
            ),
            "homepage": "/",
            "license": "MIT",
        },
        "networks": [
            {
                "name": "verimesh_auditor",
                "display_name": "VeriMesh 3-Stage Verification Pipeline",
                "front_man": "verimesh_planner",
                "hocon": "./verimesh.network.json",
                "description": (
                    "Decomposes financial compliance queries into verifiable sub-claims, retrieves "
                    "multi-tier web evidence via MCP, and flags cross-source conflicts with Tier 1-3 citations."
                ),
                "capabilities": [
                    "regulatory_conflict_audit",
                    "multi_source_provenance_verification",
                    "hk_cross_border_finance_dd",
                ],
                "input_modes": ["text/plain", "application/json"],
                "output_modes": ["text/markdown", "application/json"],
            }
        ],
        "description": (
            "Open, inspectable multi-agent fact-verification and conflict-auditing engine "
            "built on FastAPI and the Model Context Protocol (MCP)."
        ),
        "homepage": "/",
        "front_agent": "planner",
        "capabilities": {
            "streaming_sse": True,
            "provenance_citations": True,
            "conflict_auditing": True,
            "source_tier_grading": True,
            "cors_enabled": True,
            "byok_user_llm_routing": True,
            "mcp_server": "python -m src.mcp_server",
        },
        "llm_router": {
            "base_url": "https://api.otari.ai/api/v1",
            "mock": False,
            "byok_router": "https://api.otari.ai/api/v1",
        },
        "llm_routing": {
            "user_supplied_keys_supported": True,
            "publisher_funded": False,
            "offline_sandbox_available": True,
            "supported_providers": ["demo", "deepseek", "gemini", "openai_compatible"],
            "openai_compatible_examples": [
                "https://api.deepseek.com",
                "https://api.otari.ai/api/v1",
                "SCNet.AI MaaS",
                "OpenRouter",
            ],
        },
        "peer_policy": {
            "mode": "closed",
            "allowed_peers": [],
            "consent_required": True,
            "forward_private_context": False,
        },
        "links": "./links.json",
        "actions": {
            "version": 1,
            "module": "/static/site-actions.js",
            "agentTools": ["list_demo_cases", "get_demo_case"],
        },
        "endpoints": {
            "manifest": {"method": "GET", "path": "/agent-manifest.json"},
            "well_known_agent": {"method": "GET", "path": "/.well-known/agent.json"},
            "network_graph": {"method": "GET", "path": "/verimesh.network.json"},
            "links": {"method": "GET", "path": "/links.json"},
            "skill_doc": {"method": "GET", "path": "/SKILL.md"},
            "verify_sync": {"method": "POST", "path": "/api/research"},
            "verify_stream_post": {"method": "POST", "path": "/api/verify/stream"},
            "verify_stream_get": {"method": "GET", "path": "/api/verify/stream"},
            "demo_cases": {"method": "GET", "path": "/api/demo-cases"},
            "demo_case_detail": {"method": "GET", "path": "/api/demo-cases/{case_id}"},
            "agent_invoke": {"method": "POST", "path": "/api/v1/agent/invoke"},
            "health": {"method": "GET", "path": "/api/health"},
        },
        "agent_network": {
            "format": "data-only-graph",
            "entry": "planner",
            "nodes": [
                {
                    "id": "planner",
                    "name": "Planner Agent",
                    "role": "Decomposes claims into orthogonal Primary, Quantitative, and Counter-Evidence queries.",
                    "next": ["researcher"],
                },
                {
                    "id": "researcher",
                    "name": "Web Researcher Agent (MCP)",
                    "role": "Executes concurrent web_search, fetch_webpage, and grade_source_authority MCP tools.",
                    "mcp_tools": [
                        "web_search",
                        "fetch_webpage",
                        "grade_source_authority",
                        "research_and_brief",
                    ],
                    "next": ["verifier"],
                },
                {
                    "id": "verifier",
                    "name": "Verifier & Synthesizer Agent",
                    "role": "Audits cross-source conflicts, enforces closed-world citations, and emits follow-up actions.",
                    "next": [],
                },
            ],
        },
    }


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "VeriMesh", "reference": "AC-BF-1054"}


@app.get("/agent-manifest.json")
@app.get("/.well-known/agent.json")
async def agent_manifest() -> JSONResponse:
    """Open Agentic Web discovery manifest describing VeriMesh agents, BYOK routing, and MCP tools."""
    return JSONResponse(content=_build_manifest())


@app.get("/verimesh.network.json")
async def network_definition() -> JSONResponse:
    """Data-only network representation for Open Agentic Web Profile 0.3 discovery."""
    manifest = _build_manifest()
    return JSONResponse(
        content={
            "name": "verimesh_auditor",
            "front_man": "verimesh_planner",
            "llm_config": {"model_name": "alibaba/qwen3.8-flash"},
            "max_steps": 8,
            "instructions": (
                "VeriMesh verifies Hong Kong & cross-border financial regulatory claims using "
                "multi-tier MCP retrieval and adversarial conflict detection."
            ),
            "tools": [
                {
                    "name": "verimesh_planner",
                    "function": {
                        "description": "Front agent that decomposes financial/regulatory verification claims and delegates retrieval and conflict auditing.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "request": {
                                    "type": "string",
                                    "description": "The financial or regulatory claim to verify.",
                                }
                            },
                            "required": ["request"],
                        },
                    },
                    "instructions": (
                        "Decompose the user's financial/regulatory query into orthogonal sub-claims, "
                        "delegate evidence gathering to verimesh_researcher, and pass findings to verimesh_verifier. "
                        "Report only verified facts and explicitly flag source conflicts."
                    ),
                    "tools": ["verimesh_researcher", "verimesh_verifier"],
                },
                {
                    "name": "verimesh_researcher",
                    "function": {
                        "description": "Retrieves multi-tier web evidence and checks built-in Hong Kong regulatory demo scenarios.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "request": {
                                    "type": "string",
                                    "description": "Sub-claim and search dimensions to investigate.",
                                }
                            },
                            "required": ["request"],
                        },
                    },
                    "instructions": (
                        "Gather Tier 1 official regulatory sources and Tier 2/3 media coverage, "
                        "preserving source URLs, dates, and exact figures without guessing. "
                        "Use website_list_demo_cases and website_get_demo_case to inspect verified Hong Kong regulatory scenarios."
                    ),
                    "tools": ["website_list_demo_cases", "website_get_demo_case"],
                },
                {
                    "name": "verimesh_verifier",
                    "function": {
                        "description": "Audits cross-source conflicts and synthesizes provenance-graded verification verdicts.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "request": {
                                    "type": "string",
                                    "description": "Collected multi-source evidence to audit for conflicts.",
                                }
                            },
                            "required": ["request"],
                        },
                    },
                    "instructions": (
                        "Cross-check all collected claims, flag contradictions between official and secondary sources, "
                        "and output a provenance-cited verdict."
                    ),
                    "tools": [],
                },
                {
                    "name": "website_list_demo_cases",
                    "toolbox": "website_list_demo_cases",
                },
                {
                    "name": "website_get_demo_case",
                    "toolbox": "website_get_demo_case",
                },
            ],
            "network": manifest["agent_network"],
            "mcp_tools": manifest["agent_network"]["nodes"][1]["mcp_tools"],
        }
    )


@app.get("/links.json")
async def links_manifest() -> JSONResponse:
    """Peer discovery links file required by Open Agentic Web Profile 0.3."""
    return JSONResponse(content={"peers": {}})


@app.get("/SKILL.md")
async def skill_doc() -> FileResponse:
    """Expose reusable MCP Skill documentation over HTTP."""
    return FileResponse(BASE_DIR / "SKILL.md", media_type="text/markdown")


@app.get("/api/demo-cases")
async def list_demo_cases() -> dict:
    """Return built-in Hong Kong financial & regulatory verification presets."""
    return {
        "cases": [
            {"id": c.id, "label": c.label, "topic": c.topic}
            for c in DEMO_SCENARIOS
        ]
    }


@app.get("/api/demo-cases/{case_id}")
async def demo_case_detail(case_id: str) -> dict:
    for scenario in DEMO_SCENARIOS:
        if scenario.id == case_id:
            return asdict(scenario)
    raise HTTPException(status_code=404, detail="Demo case not found")


async def _validate_provider(payload: ResearchRequest) -> None:
    if (payload.base_url or "").strip() and payload.provider in ("deepseek", "openai_compatible"):
        if not (payload.api_key or "").strip():
            raise HTTPException(status_code=400, detail="Custom base_url requires an API key")
        safe, _ = await run_in_threadpool(is_safe_public_url, payload.base_url.strip())
        if not safe:
            raise HTTPException(status_code=400, detail="Invalid provider URL")


@app.post("/api/v1/agent/invoke")
async def agent_invoke(payload: AgentInvokeRequest):
    try:
        report = await run_research(payload)
    except HTTPException as exc:
        # Provider errors can contain credentials or other request details.
        detail = "Invalid provider configuration" if exc.status_code == 400 else "Research failed"
        raise HTTPException(status_code=exc.status_code, detail=detail) from exc

    if payload.output_format == "markdown":
        return PlainTextResponse(report["report_markdown"], media_type="text/markdown")

    sources = report["sources"]
    return {
        "reference": "AC-BF-1054",
        "status": "ok",
        "mode": report["mode"],
        "conflict_count": report["conflict_count"],
        "mcp_calls": report["mcp_calls"],
        "tier_summary": {
            f"tier_{n}": sum(source["tier"].startswith(f"Tier {n}") for source in sources)
            for n in (1, 2, 3)
        },
        "citation_audit": report.get("citation_audit", {}),
        "token_usage": report.get("token_usage", {}),
        "sources": sources,
        "report_markdown": report["report_markdown"],
    }


@app.post("/api/research")
async def run_research(payload: ResearchRequest) -> dict:
    await _validate_provider(payload)
    try:
        agent = MultiAgentResearcher(
            provider=payload.provider,
            model=payload.model,
            api_key=payload.api_key,
            base_url=payload.base_url,
        )
        report = await agent.run(topic=payload.topic, urls=payload.urls)
        return asdict(report)
    except LLMConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Research failed") from exc


def _stream_verification_response(
    topic: str,
    urls: list[str],
    provider: Provider,
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
) -> StreamingResponse:
    async def event_generator():
        try:
            agent = MultiAgentResearcher(
                provider=provider,
                model=model,
                api_key=api_key,
                base_url=base_url,
            )
            async for event_type, payload in agent.run_stream(topic=topic, urls=urls):
                yield f"event: {event_type}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        except LLMConfigError as exc:
            err = {"detail": str(exc)}
            yield f"event: error_event\ndata: {json.dumps(err, ensure_ascii=False)}\n\n"
        except Exception as exc:
            err = {"detail": "Verification failed"}
            yield f"event: error_event\ndata: {json.dumps(err, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@app.post("/api/verify/stream")
async def stream_verification_post(payload: ResearchRequest) -> StreamingResponse:
    """SSE stream endpoint accepting BYOK credentials safely in POST JSON body."""
    await _validate_provider(payload)
    return _stream_verification_response(
        topic=payload.topic,
        urls=payload.urls,
        provider=payload.provider,
        model=payload.model,
        api_key=payload.api_key,
        base_url=payload.base_url,
    )


@app.get("/api/verify/stream")
async def stream_verification_get(
    q: str = Query(..., min_length=2, max_length=2000, description="Claim or topic to verify"),
    provider: Provider = Query(default="deepseek"),
    urls: str = Query(default="", max_length=4000, description="Optional newline or comma-separated seed URLs (max 10)"),
) -> StreamingResponse:
    """GET SSE stream endpoint for server-configured or demo runs without user secrets."""
    seed_urls = [u.strip() for u in urls.replace(",", "\n").splitlines() if u.strip()][:10]
    return _stream_verification_response(topic=q, urls=seed_urls, provider=provider)
