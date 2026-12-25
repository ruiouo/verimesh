import unittest
from unittest.mock import AsyncMock, patch

import httpx

from src.agent.orchestrator import MultiAgentResearcher
from src.skills.web_research import _core_keywords, search_web_resilient


class WebSearchTests(unittest.IsolatedAsyncioTestCase):
    async def test_challenge_fallback(self):
        requests = []

        async def respond(client, request, **kwargs):
            requests.append(request.url)
            host = request.url.host
            if host.endswith("duckduckgo.com"):
                return httpx.Response(202, request=request)
            if host == "www.bing.com":
                body = "<rss><item><title>HKMA 香港 取消 生效日期</title><link>https://www.hkma.gov.hk/a</link></item></rss>"
            elif host == "news.google.com":
                body = """<rss><item><title>香港 取消 生效日期</title>
                    <link>https://news.google.com/rss/articles/abc</link>
                    <description>&lt;b&gt;May 1&lt;/b&gt;</description>
                    <source url="https://publisher.hk">Publisher</source></item></rss>"""
            else:
                return httpx.Response(200, request=request, json={
                    "query": {"search": [{"title": "香港 取消 生效日期"}]}
                })
            return httpx.Response(200, text=body, request=request)

        with patch.object(httpx.AsyncClient, "send", respond):
            hits = await search_web_resilient("site:hkma.gov.hk 香港 取消 生效日期")
        self.assertEqual(len(hits), 3)
        self.assertEqual(hits[0].url, "https://www.hkma.gov.hk/a")
        self.assertTrue(any("May 1 (Source: https://publisher.hk)" in h.snippet for h in hits))
        srsearch = [u.params["srsearch"] for u in requests if u.host == "zh.wikipedia.org"][0]
        self.assertIn("香港", srsearch)
        self.assertIn("取消", srsearch)
        self.assertIn("生效日期", srsearch)
        self.assertNotIn("site:", srsearch)
        self.assertEqual(sum(u.host.endswith("duckduckgo.com") for u in requests), 2)

    async def test_core_keywords_preserves_jurisdiction_and_predicates(self):
        kw = _core_keywords("site:hkma.gov.hk 请问香港取消印花税的生效日期是什么时候")
        self.assertIn("香港", kw)
        self.assertIn("取消印花税", kw)
        self.assertIn("生效日期", kw)
        self.assertNotIn("site:", kw)

    async def test_snippets_reach_verifier(self):
        urls = ["https://a.example.org/0", "https://b.example.org/1", "https://c.example.org/2"]
        urls.append("https://news.google.com/rss/articles/abc")
        hits = [
            dict(url=u, title="Title", snippet="Stablecoin capital evidence " + str(i))
            for i, u in enumerate(urls[:3])
        ]
        # Thin Google News redirect stub repeating headline + source must be dropped.
        hits.append(dict(url=urls[3], title="Headline", snippet="Headline (Source: https://www.hkma.gov.hk)"))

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
        agent._synthesize = AsyncMock(return_value="Verified report [1].")
        with patch("src.agent.orchestrator.invoke_mcp_tool", invoke):
            await agent.run("stablecoin capital")
        pages = agent._synthesize.await_args.args[1]
        self.assertEqual([p.url for p in pages], urls[:3])
        for index, page in enumerate(pages):
            self.assertEqual(page.text, f"[Search snippet only]\nTitle\nStablecoin capital evidence {index}")

    async def test_cn_bing_redirect_rejected_and_offtopic_filtered(self):
        from src.skills.web_research import _headers_for_url, _search_bing_rss

        async def cn_bing(client, request, **kwargs):
            return httpx.Response(
                200,
                text="<rss><item><title>霍尔传感器</title><link>https://zhuanlan.zhihu.com/p/1</link></item></rss>",
                request=httpx.Request("GET", "https://cn.bing.com/search?q=HKMA"),
            )

        with patch.object(httpx.AsyncClient, "send", cn_bing):
            self.assertEqual(await _search_bing_rss("HKMA stablecoin"), [])

        self.assertIn("VeriMesh/", _headers_for_url("https://en.wikipedia.org/wiki/Stamp_duty")["User-Agent"])

        async def noisy_fallback(client, request, **kwargs):
            host = request.url.host
            if host.endswith("duckduckgo.com"):
                return httpx.Response(202, request=request)
            if host == "en.wikipedia.org":
                return httpx.Response(200, request=request, json={
                    "query": {"search": [{"title": "Sonic the Hedgehog", "snippet": "Released for GBA handheld"}]}
                })
            return httpx.Response(200, text="<rss></rss>", request=request)

        with patch.object(httpx.AsyncClient, "send", noisy_fallback):
            hits = await search_web_resilient("GBA Wealth Management Connect quota")
        self.assertEqual(hits, [])
