import unittest
from unittest.mock import AsyncMock, patch

import httpx

from src.agent.orchestrator import MultiAgentResearcher
from src.skills.web_research import search_web_resilient


class WebSearchTests(unittest.IsolatedAsyncioTestCase):
    async def test_challenge_fallback(self):
        requests = []

        async def respond(client, request, **kwargs):
            requests.append(request.url)
            host = request.url.host
            if host.endswith("duckduckgo.com"):
                return httpx.Response(202, request=request)
            if host == "www.bing.com":
                body = "<rss><item><title>香港</title><link>https://example.org</link></item></rss>"
            elif host == "news.google.com":
                body = """<rss><item><title>強積金對沖</title>
                    <link>https://news.google.com/rss/articles/abc</link>
                    <description>&lt;b&gt;May 1&lt;/b&gt;</description>
                    <source url="https://publisher.hk">Publisher</source></item></rss>"""
            else:
                return httpx.Response(200, request=request, json={
                    "query": {"search": [{"title": "強積金對沖機制"}]}
                })
            return httpx.Response(200, text=body, request=request)

        with patch.object(httpx.AsyncClient, "send", respond):
            hits = await search_web_resilient("核验香港取消强积金对冲安排的具体生效日期")
        self.assertEqual(len(hits), 3)
        self.assertIn("May 1 (Source: https://publisher.hk)", hits[0].snippet)
        self.assertEqual([u.params["srsearch"] for u in requests
                          if u.host == "zh.wikipedia.org"], ["强积金对冲"])
        self.assertEqual(sum(u.host.endswith("duckduckgo.com") for u in requests), 2)

    async def test_snippets_reach_verifier(self):
        urls = ["https://example.org/" + str(i) for i in range(3)]
        urls.append("https://news.google.com/rss/articles/abc")
        hits = [dict(url=u, title="Title", snippet="Evidence " + str(i))
                for i, u in enumerate(urls)]

        async def invoke(name, args):
            if name == "web_search":
                return hits
            if name == "grade_source_authority":
                return {"tier": "Tier 3"}
            return [{"text": ""}, {"text": "Blocked"}, {"error": "403"},
                    {"text": "Redirect" * 100}][urls.index(args["url"])]

        agent = MultiAgentResearcher(provider="demo")
        agent.provider = "deepseek"
        plan = {"intent_summary": "test", "queries": [{"id": "1", "angle": "a", "query": "q"}]}
        agent._plan_queries = AsyncMock(return_value=plan)
        agent._synthesize = AsyncMock(return_value="report")
        with patch("src.agent.orchestrator.invoke_mcp_tool", invoke):
            await agent.run("test")
        pages = agent._synthesize.await_args.args[1]
        self.assertEqual([p.url for p in pages], urls)
        for index, page in enumerate(pages):
            self.assertEqual(page.text, f"[Search snippet only]\nTitle\nEvidence {index}")
