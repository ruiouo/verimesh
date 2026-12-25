"""MCP Server exposing VeriMesh research and authority-grading tools."""

from __future__ import annotations

import json
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:  # pragma: no cover - compatibility with mcp 1.x
    from mcp.server.fastmcp import FastMCP as MCPServer  # type: ignore[assignment]

from src.llm_client import Provider
from src.skills.web_research import (
    evaluate_source_tier,
    fetch_page,
    search_web_resilient,
)

mcp = MCPServer("verimesh-research-mcp")


@mcp.tool()
async def web_search(query: str, max_results: int = 5) -> list[dict[str, str]]:
    """Search the public web for a query and return titles, URLs, snippets, and publisher URLs."""
    results = await search_web_resilient(query, max_results=max_results)
    return [
        {
            "title": r.title,
            "url": r.url,
            "snippet": r.snippet,
            "publisher_url": r.publisher_url,
        }
        for r in results
    ]


@mcp.tool()
async def fetch_webpage(url: str, max_chars: int = 8000) -> dict[str, Any]:
    """Fetch a webpage, PDF, or JSON endpoint and extract readable text plus same-domain links."""
    page = await fetch_page(url, max_chars=max_chars)
    return {
        "url": page.url,
        "title": page.title,
        "text": page.text,
        "error": page.error,
        "links": page.links or [],
    }


@mcp.tool()
async def grade_source_authority(url: str) -> dict[str, str]:
    """Classify a source URL into Tier 1 (Official), Tier 2 (Authoritative), or Tier 3."""
    return {"url": url, "tier": evaluate_source_tier(url)}


@mcp.tool()
async def research_and_brief(
    topic: str,
    urls: list[str] | None = None,
    provider: Provider = "deepseek",
) -> str:
    """Research a topic via VeriMesh's 3-stage pipeline (supports demo replay and live MCP verification)."""
    from src.agent.orchestrator import MultiAgentResearcher

    report = await MultiAgentResearcher(provider=provider).run(topic=topic, urls=urls)
    return report.report_markdown


async def invoke_mcp_tool(name: str, arguments: dict[str, Any]) -> Any:
    """Invoke a registered tool through the MCP server interface and decode its payload."""
    result = await mcp.call_tool(name, arguments)
    structured = getattr(result, "structured_content", None)
    if structured is not None:
        if isinstance(structured, dict) and list(structured.keys()) == ["result"]:
            return structured["result"]
        return structured

    content_items = getattr(result, "content", None) or []
    if not content_items:
        return None

    texts = [getattr(item, "text", "") for item in content_items if getattr(item, "text", None)]
    if not texts:
        return None
    if len(texts) == 1:
        raw = texts[0]
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw

    parsed_items = []
    for raw in texts:
        try:
            parsed_items.append(json.loads(raw))
        except json.JSONDecodeError:
            parsed_items.append(raw)
    return parsed_items


if __name__ == "__main__":
    mcp.run()
