"""MCP Server exposing VeriMesh research and authority-grading tools."""

from __future__ import annotations

import json
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:  # pragma: no cover - compatibility with mcp 1.x
    from mcp.server.fastmcp import FastMCP as MCPServer  # type: ignore[assignment]

from src.llm_client import Provider, UnifiedLLMClient
from src.skills.web_research import (
    evaluate_source_tier,
    fetch_page,
    fetch_pages,
    search_web_resilient,
)

mcp = MCPServer("verimesh-research-mcp")


@mcp.tool()
async def web_search(query: str, max_results: int = 5) -> list[dict[str, str]]:
    """Search the public web for a query and return titles, URLs, and snippets."""
    results = await search_web_resilient(query, max_results=max_results)
    return [{"title": r.title, "url": r.url, "snippet": r.snippet} for r in results]


@mcp.tool()
async def fetch_webpage(url: str, max_chars: int = 8000) -> dict[str, str | None]:
    """Fetch a webpage or JSON endpoint and extract clean readable text."""
    page = await fetch_page(url, max_chars=max_chars)
    return {
        "url": page.url,
        "title": page.title,
        "text": page.text,
        "error": page.error,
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
    """Research a topic via VeriMesh (supports demo zero-quota replay and live MCP verification)."""
    if provider == "demo":
        from src.agent.orchestrator import MultiAgentResearcher

        report = await MultiAgentResearcher(provider="demo").run(topic=topic, urls=urls)
        return report.report_markdown

    target_urls = list(urls or [])[:10]
    if not target_urls:
        search_hits = await search_web_resilient(topic, max_results=4)
        target_urls = [hit.url for hit in search_hits]

    pages = await fetch_pages(target_urls, max_chars=5000) if target_urls else []
    evidence_blocks = []
    for idx, page in enumerate(pages, start=1):
        if page.error or not page.text:
            continue
        tier = evaluate_source_tier(page.url)
        evidence_blocks.append(f"[{idx}] {page.title} ({tier} — {page.url})\n{page.text[:3500]}")

    evidence_text = "\n\n---\n\n".join(evidence_blocks) or "No external pages could be fetched."
    llm = UnifiedLLMClient(provider=provider)
    return await llm.generate(
        system_prompt=(
            "You are a rigorous financial & regulatory research analyst. Synthesize a concise, "
            "structured brief with citations like [1], [2]. Flag any conflicting figures explicitly. "
            "Do not invent facts outside the provided evidence."
        ),
        user_prompt=f"Topic: {topic}\n\nEvidence:\n{evidence_text}",
    )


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
