"""Automated verification suite for VeriMesh API, MCP tools, CORS, and Demo Replay."""

from __future__ import annotations

import asyncio
import json
import unittest

from fastapi.testclient import TestClient

from src.app import app
from src.mcp_server import invoke_mcp_tool
from src.skills.web_research import is_safe_public_url


class VeriMeshTestSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_health_and_cors(self) -> None:
        resp = self.client.get("/api/health", headers={"Origin": "https://example.com"})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["reference"], "AC-BF-1054")
        self.assertEqual(resp.headers.get("access-control-allow-origin"), "*")

    def test_agent_manifests(self) -> None:
        for path in ("/agent-manifest.json", "/.well-known/agent.json"):
            resp = self.client.get(path, headers={"Origin": "https://agentic-web.example"})
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.headers.get("access-control-allow-origin"), "*")
            manifest = resp.json()
            self.assertEqual(manifest["spec_version"], "0.3")
            self.assertEqual(manifest["competition_reference"], "AC-BF-1054")
            self.assertEqual(manifest["wwaw_profile"], "worldwide-agentic-web-mvp-0.3")
            self.assertTrue(manifest["llm_routing"]["user_supplied_keys_supported"])
            self.assertEqual(len(manifest["agent_network"]["nodes"]), 3)

        net_resp = self.client.get("/verimesh.network.json")
        self.assertEqual(net_resp.status_code, 200)
        self.assertEqual(net_resp.json()["name"], "verimesh_auditor")

        links_resp = self.client.get("/links.json")
        self.assertEqual(links_resp.status_code, 200)
        self.assertEqual(links_resp.json(), {"peers": {}})

        skill_resp = self.client.get("/SKILL.md")
        self.assertEqual(skill_resp.status_code, 200)

    def test_ssrf_url_guard(self) -> None:
        self.assertFalse(is_safe_public_url("http://127.0.0.1:8000/secret")[0])
        self.assertFalse(is_safe_public_url("http://[::ffff:127.0.0.1]:8000/secret")[0])
        self.assertFalse(is_safe_public_url("http://[::1]:8000/secret")[0])
        self.assertFalse(is_safe_public_url("http://[::]:8000/secret")[0])
        self.assertFalse(is_safe_public_url("http://100.64.0.1/internal")[0])
        self.assertFalse(is_safe_public_url("http://169.254.169.254/latest/meta-data/")[0])
        self.assertFalse(is_safe_public_url("file:///C:/Windows/System32/drivers/etc/hosts")[0])
        self.assertTrue(is_safe_public_url("https://www.hkma.gov.hk/")[0])

    def test_source_tier_anti_spoofing(self) -> None:
        from src.skills.web_research import evaluate_source_tier

        self.assertEqual(
            evaluate_source_tier("https://evil.example/?ref=hkma.gov.hk"),
            "Tier 3 (Secondary/Web)",
        )
        self.assertEqual(
            evaluate_source_tier("https://evil-hkma.gov.hk.attacker.com/news"),
            "Tier 3 (Secondary/Web)",
        )
        self.assertEqual(
            evaluate_source_tier("https://www.hkma.gov.hk/eng/key-functions/stablecoins/"),
            "Tier 1 (Official/Primary)",
        )
        self.assertEqual(
            evaluate_source_tier("https://www.reuters.com/markets/"),
            "Tier 2 (Authoritative)",
        )

    def test_demo_cases_and_zero_quota_research(self) -> None:
        cases_resp = self.client.get("/api/demo-cases")
        self.assertEqual(cases_resp.status_code, 200)
        cases = cases_resp.json()["cases"]
        self.assertGreaterEqual(len(cases), 3)

        for case in cases:
            with self.subTest(case=case["id"]):
                resp = self.client.post(
                    "/api/research",
                    json={"topic": case["topic"], "provider": "demo"},
                )
                self.assertEqual(resp.status_code, 200)
                report = resp.json()
                self.assertEqual(report["mode"], "demo_replay")
                self.assertGreaterEqual(report["conflict_count"], 1)
                if case["id"] == "hkma_stablecoin_en":
                    self.assertEqual(report["conflict_count"], 3)
                    self.assertEqual(report["report_markdown"].count("✅ Consensus"), 1)
                self.assertGreaterEqual(report["mcp_calls"], 2)
                self.assertTrue(
                    any(s.get("tier") == "Tier 1 (Official/Primary)" for s in report.get("sources", [])),
                    f"Missing Tier 1 citation for case {case['id']}",
                )
                self.assertIn("Actionable Follow-up Recommendations", report["report_markdown"])
                if case["id"] == "hkma_stablecoin_en":
                    self.assertIn("Stablecoin", report["report_markdown"])

    def test_post_sse_stream_demo(self) -> None:
        resp = self.client.post(
            "/api/verify/stream",
            json={"topic": "HKMA stablecoin minimum capital", "provider": "demo"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.text
        self.assertIn("event: stage", body)
        self.assertIn("event: final_report", body)
        final_chunk = body.split("event: final_report\ndata: ", 1)[1].split("\n\n", 1)[0]
        parsed = json.loads(final_chunk)
        self.assertEqual(parsed["provider"], "demo")
        self.assertGreaterEqual(len(parsed["sources"]), 3)

    def test_mcp_grade_source_authority(self) -> None:
        tier1 = asyncio.run(
            invoke_mcp_tool(
                "grade_source_authority",
                {"url": "https://www.hkma.gov.hk/eng/key-functions/stablecoins/"},
            )
        )
        tier3 = asyncio.run(
            invoke_mcp_tool(
                "grade_source_authority",
                {"url": "https://random-blog.example.org/post"},
            )
        )
        self.assertEqual(tier1["tier"], "Tier 1 (Official/Primary)")
        self.assertEqual(tier3["tier"], "Tier 3 (Secondary/Web)")

    def test_mcp_web_search_unwraps_list_payload(self) -> None:
        from unittest.mock import AsyncMock, patch
        from src.skills.web_research import SearchResult

        fake_hits = [SearchResult(title="HKMA", url="https://www.hkma.gov.hk/", snippet="Official release")]
        with patch("src.mcp_server.search_web_resilient", new=AsyncMock(return_value=fake_hits)):
            res = asyncio.run(invoke_mcp_tool("web_search", {"query": "HKMA", "max_results": 2}))
        self.assertIsInstance(res, list)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["url"], "https://www.hkma.gov.hk/")

    def test_conflict_count_dedup_and_negation(self) -> None:
        from src.agent.orchestrator import _count_conflicts

        md = (
            "## Matrix\n"
            "| Claim | Finding | Status | Conf | Refs |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| Capital | HK$25M vs HK$5M | ⚠️ Conflict | High | [1], [2] |\n"
            "| Reserves | No conflicts found | ✅ Consensus | High | [1] |\n\n"
            "## Callouts\n"
            "- ⚠️ Conflict Detected — Capital mismatch restated.\n\n"
            "## Appendix Table\n"
            "| Note | Detail |\n"
            "| :--- | :--- |\n"
            "| Conflict glossary | Informational row only |\n"
        )
        self.assertEqual(_count_conflicts(md), 1)

        prose_only = (
            "- ⚠️ Conflict Detected — Reserve figures differ.\n"
            "- Zero conflicts on licensing scope.\n"
            "- 无实质冲突。\n"
        )
        self.assertEqual(_count_conflicts(prose_only), 1)

    def test_citation_audit_grounding_and_hallucination(self) -> None:
        from src.agent.orchestrator import _audit_citations

        ok = _audit_citations("Claim [1] and [2], link [1](https://example.com).", 2)
        self.assertTrue(ok["grounding_ok"])
        self.assertEqual(ok["cited_ids"], [1, 2])
        self.assertEqual(ok["out_of_range_ids"], [])

        bad = _audit_citations("Claim [1] and hallucinated [5].", 2)
        self.assertFalse(bad["grounding_ok"])
        self.assertEqual(bad["out_of_range_ids"], [5])

        missing = _audit_citations("No inline citations here.", 2)
        self.assertFalse(missing["grounding_ok"])

    def test_demo_scenario_traditional_chinese_and_id_routing(self) -> None:
        from src.demo_cases import match_demo_scenario

        self.assertEqual(match_demo_scenario("new_cies_rules").id, "new_cies_rules")
        self.assertEqual(match_demo_scenario("香港新資本投資者入境計劃物業上限").id, "new_cies_rules")
        self.assertEqual(match_demo_scenario("大灣區跨境理財通雙通道 150 萬額度").id, "wmc_2_quota")

    def test_mcp_research_and_brief_demo(self) -> None:
        res = asyncio.run(
            invoke_mcp_tool(
                "research_and_brief",
                {"topic": "HKMA stablecoin Cap. 656", "provider": "demo"},
            )
        )
        self.assertIsInstance(res, str)
        self.assertIn("Executive Verdict", res)
        self.assertIn("HK$25", res)

    def test_request_validation_limits(self) -> None:
        too_long = "A" * 2001
        too_many_urls = [f"https://example.com/{i}" for i in range(11)]
        for path in ("/api/research", "/api/v1/agent/invoke"):
            self.assertEqual(
                self.client.post(path, json={"topic": too_long, "provider": "demo"}).status_code,
                422,
            )
            self.assertEqual(
                self.client.post(
                    path,
                    json={"topic": "HKMA stablecoin", "urls": too_many_urls, "provider": "demo"},
                ).status_code,
                422,
            )

    def test_agent_invoke_includes_citation_audit(self) -> None:
        resp = self.client.post(
            "/api/v1/agent/invoke",
            json={"query": "HKMA stablecoin Cap. 656", "provider": "demo"},
        )
        self.assertEqual(resp.status_code, 200)
        audit = resp.json().get("citation_audit")
        self.assertIsInstance(audit, dict)
        self.assertTrue(audit["grounding_ok"])
        self.assertEqual(audit["out_of_range_ids"], [])

    def test_fetch_page_response_size_cap(self) -> None:
        from unittest.mock import patch
        import httpx
        from src.skills.web_research import MAX_RESPONSE_BYTES, fetch_page

        async def huge_cl(self, request, **kwargs):
            return httpx.Response(
                200,
                headers={"content-type": "text/html", "content-length": str(MAX_RESPONSE_BYTES + 10)},
                content=b"ok",
                request=request,
            )

        with patch("src.skills.web_research.is_safe_public_url", return_value=(True, None)):
            with patch.object(httpx.AsyncClient, "send", huge_cl):
                page = asyncio.run(fetch_page("https://example.com/huge.html"))
        self.assertIsNotNone(page.error)
        self.assertIn("too large", page.error.lower())

    def test_live_pipeline_tool_exception_isolation(self) -> None:
        from unittest.mock import AsyncMock, patch
        from src.agent.orchestrator import MultiAgentResearcher

        async def flaky_invoke(name: str, args: dict):
            if name == "web_search":
                if args["query"] == "q_fail":
                    raise RuntimeError("search boom")
                return [{"title": "HKMA", "url": "https://www.hkma.gov.hk/", "snippet": "Official HK$25M rule"}]
            if name == "fetch_webpage":
                raise RuntimeError("fetch timeout")
            if name == "grade_source_authority":
                return {"tier": "Tier 1 (Official/Primary)"}
            return None

        agent = MultiAgentResearcher(provider="demo")
        agent.provider = "deepseek"
        agent._plan_queries = AsyncMock(
            return_value={
                "intent_summary": "resilience test",
                "queries": [
                    {"id": "Q1", "angle": "fail", "query": "q_fail"},
                    {"id": "Q2", "angle": "ok", "query": "q_ok"},
                ],
            }
        )
        agent._synthesize = AsyncMock(return_value="Verified finding [1].")
        with patch("src.agent.orchestrator.invoke_mcp_tool", flaky_invoke):
            report = asyncio.run(agent.run("HKMA resilient check"))
        self.assertEqual(len(report.sources), 1)
        self.assertEqual(report.sources[0]["tier"], "Tier 1 (Official/Primary)")
        self.assertTrue(report.citation_audit["grounding_ok"])


if __name__ == "__main__":
    unittest.main()
