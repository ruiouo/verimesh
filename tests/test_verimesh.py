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
        self.assertFalse(is_safe_public_url("http://169.254.169.254/latest/meta-data/")[0])
        self.assertFalse(is_safe_public_url("file:///C:/Windows/System32/drivers/etc/hosts")[0])
        self.assertTrue(is_safe_public_url("https://www.hkma.gov.hk/")[0])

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


if __name__ == "__main__":
    unittest.main()
