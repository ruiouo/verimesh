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

        year_safe = _audit_citations("Effective in [2026] per official guidance [1].", 1)
        self.assertTrue(year_safe["grounding_ok"])
        self.assertEqual(year_safe["cited_ids"], [1])
        self.assertEqual(year_safe["out_of_range_ids"], [])

    def test_extract_relevant_excerpt_keeps_deep_clause(self) -> None:
        from src.agent.orchestrator import _extract_relevant_excerpt

        long_doc = ("Property stamp duty preamble. " * 220) + "Stock transfer stamp duty is 0.1% on each side."
        excerpt = _extract_relevant_excerpt(long_doc, "Hong Kong stock transfer stamp duty rate", max_chars=1800)
        self.assertIn("0.1% on each side", excerpt)
        self.assertLessEqual(len(excerpt), 1800)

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
        self.assertIsInstance(resp.json().get("token_usage"), dict)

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
                return [{"title": "HKMA Stablecoin", "url": "https://www.hkma.gov.hk/", "snippet": "Official HKMA stablecoin HK$25M rule"}]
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
            report = asyncio.run(agent.run("HKMA stablecoin check"))
        self.assertEqual(len(report.sources), 1)
        self.assertEqual(report.sources[0]["tier"], "Tier 1 (Official/Primary)")
        self.assertTrue(report.citation_audit["grounding_ok"])

    def test_mcp_research_and_brief_live_uses_orchestrator(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch

        fake_run = AsyncMock(return_value=SimpleNamespace(report_markdown="## Executive Verdict\nRouted [1]."))
        with patch("src.agent.orchestrator.MultiAgentResearcher.run", fake_run):
            out = asyncio.run(
                invoke_mcp_tool("research_and_brief", {"topic": "HKMA Cap. 656", "provider": "deepseek"})
            )
        self.assertIn("Routed [1].", out)
        fake_run.assert_awaited_once()

    def test_seed_urls_skip_planner(self) -> None:
        from unittest.mock import AsyncMock, patch
        from src.agent.orchestrator import MultiAgentResearcher

        async def ok_invoke(name: str, args: dict):
            if name == "fetch_webpage":
                return {"url": args["url"], "title": "HKMA", "text": "Official content " * 10, "error": None}
            if name == "grade_source_authority":
                return {"tier": "Tier 1 (Official/Primary)"}
            return []

        agent = MultiAgentResearcher(provider="demo")
        agent.provider = "deepseek"
        agent._plan_queries = AsyncMock(side_effect=AssertionError("Planner must be skipped for seed URLs"))
        agent._synthesize = AsyncMock(return_value="Grounded claim [1].")
        with patch("src.agent.orchestrator.invoke_mcp_tool", ok_invoke):
            report = asyncio.run(agent.run("Check URL", urls=["https://www.hkma.gov.hk/"]))
        self.assertEqual(len(report.sources), 1)
        agent._plan_queries.assert_not_awaited()

    def test_rank_and_limit_urls_prioritizes_tier1_and_caps_host(self) -> None:
        from src.agent.orchestrator import _rank_and_limit_urls

        raw = [
            "https://blog.example.com/1",
            "https://blog.example.com/2",
            "https://blog.example.com/3",
            "https://spam.example.org/1",
            "https://www.reuters.com/markets/a",
            "https://www.hkma.gov.hk/1",
            "https://www.hkma.gov.hk/2",
            "https://www.hkma.gov.hk/3",
            "https://www.sfc.hk/1",
        ]
        ranked = _rank_and_limit_urls(raw, limit=6, per_host=2)
        self.assertEqual(len(ranked), 6)
        self.assertEqual(ranked[:3], [
            "https://www.hkma.gov.hk/1",
            "https://www.hkma.gov.hk/2",
            "https://www.sfc.hk/1",
        ])
        self.assertEqual(ranked[3], "https://www.reuters.com/markets/a")
        self.assertNotIn("https://www.hkma.gov.hk/3", ranked)
        self.assertNotIn("https://blog.example.com/3", ranked)

    def test_count_conflicts_uses_matrix_status_column_only(self) -> None:
        from src.agent.orchestrator import _count_conflicts

        md = (
            "## Summary Table\n"
            "| Metric | Note |\n"
            "| :--- | :--- |\n"
            "| Dummy | ⚠️ Ignore earlier table |\n\n"
            "## Multi-Source Verification Matrix\n"
            "| Claim / Key Dimension | Verified Finding | Agreement Status | Confidence | Sources |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| Governance | Discusses conflict of interest policy | ✅ Consensus | High | [1] |\n"
            "| Capital | HK$25M vs HK$5M | ⚠️ Conflict | High | [1], [2] |\n"
        )
        self.assertEqual(_count_conflicts(md), 1)

    def test_citation_repair_and_downgrade_banner(self) -> None:
        from unittest.mock import AsyncMock, patch
        from src.agent.orchestrator import MultiAgentResearcher

        async def ok_invoke(name: str, args: dict):
            if name == "fetch_webpage":
                return {"url": args["url"], "title": "HKMA", "text": "Official text " * 10, "error": None}
            if name == "grade_source_authority":
                return {"tier": "Tier 1 (Official/Primary)"}
            return []

        agent = MultiAgentResearcher(provider="demo")
        agent.provider = "deepseek"
        agent._synthesize = AsyncMock(return_value="Hallucinated claim [9].")
        agent._repair_citations = AsyncMock(return_value="Still broken [9].")
        with patch("src.agent.orchestrator.invoke_mcp_tool", ok_invoke):
            report = asyncio.run(agent.run("Test repair", urls=["https://www.hkma.gov.hk/"]))
        agent._repair_citations.assert_awaited_once()
        self.assertTrue(report.citation_audit.get("repair_attempted"))
        self.assertTrue(report.citation_audit.get("downgraded"))
        self.assertIn("Citation Grounding Warning", report.report_markdown)

    def test_pdf_extraction_failure_returns_error_not_placeholder(self) -> None:
        from unittest.mock import patch
        import httpx
        from src.skills.web_research import fetch_page
        from src.agent.orchestrator import _evidence

        async def bad_pdf(self, request, **kwargs):
            return httpx.Response(
                200,
                headers={"content-type": "application/pdf"},
                content=b"%PDF-broken-bytes",
                request=request,
            )

        with patch("src.skills.web_research.is_safe_public_url", return_value=(True, None)):
            with patch.object(httpx.AsyncClient, "send", bad_pdf):
                page = asyncio.run(fetch_page("https://www.hkma.gov.hk/doc/circular.pdf"))
        self.assertEqual(page.text, "")
        self.assertEqual(page.error, "PDF text extraction failed")
        self.assertIsNone(_evidence(page.url, {"url": page.url, "text": "[PDF document detected; skip]"}, {}))

    def test_llm_client_tracks_usage(self) -> None:
        from src.llm_client import UnifiedLLMClient

        client = UnifiedLLMClient(provider="deepseek")
        client._record_usage(120, 45)
        client._record_usage(80, 30, 115)
        self.assertEqual(client.last_usage, {"prompt_tokens": 80, "completion_tokens": 30, "total_tokens": 115})
        self.assertEqual(client.total_usage, {"prompt_tokens": 200, "completion_tokens": 75, "total_tokens": 280})

    def test_empty_evidence_short_circuits_llm_synthesis(self) -> None:
        from unittest.mock import AsyncMock
        from src.agent.orchestrator import MultiAgentResearcher

        agent = MultiAgentResearcher(provider="demo")
        agent.provider = "deepseek"
        agent.llm.generate = AsyncMock(side_effect=AssertionError("LLM must not be called with empty evidence"))
        md = asyncio.run(agent._synthesize("Check claim", [], {}))
        self.assertIn("Unverified / Insufficient Evidence", md)
        agent.llm.generate.assert_not_awaited()

    def test_tier1_one_hop_drilldown_fetches_matching_pdf_or_faq(self) -> None:
        from unittest.mock import AsyncMock, patch
        from src.agent.orchestrator import MultiAgentResearcher

        fetched: list[str] = []

        async def mock_invoke(name: str, args: dict):
            if name == "fetch_webpage":
                u = args["url"]
                fetched.append(u)
                if u == "https://www.hkma.gov.hk/portal/":
                    return {
                        "url": u,
                        "title": "HKMA Portal",
                        "text": "Overview of Hong Kong stablecoin regime " * 5,
                        "error": None,
                        "links": [
                            {"url": "https://www.hkma.gov.hk/contact/", "text": "Contact Us"},
                            {"url": "https://www.hkma.gov.hk/docs/explanatory_note_capital_interest.pdf", "text": "Explanatory Note on Capital and Interest PDF"},
                        ],
                    }
                return {
                    "url": u,
                    "title": "Explanatory Note PDF",
                    "text": "Minimum paid-up capital is HK$25 million and issuers may not pay interest to holders. " * 4,
                    "error": None,
                    "links": [],
                }
            if name == "grade_source_authority":
                return {"tier": "Tier 1 (Official/Primary)"}
            return []

        agent = MultiAgentResearcher(provider="demo")
        agent.provider = "deepseek"
        agent._synthesize = AsyncMock(return_value="HK$25M capital and no interest [2].")
        with patch("src.agent.orchestrator.invoke_mcp_tool", mock_invoke):
            report = asyncio.run(
                agent.run("HKMA Cap. 656 paid-up capital interest", urls=["https://www.hkma.gov.hk/portal/"])
            )
        self.assertIn("https://www.hkma.gov.hk/docs/explanatory_note_capital_interest.pdf", fetched)
        self.assertNotIn("https://www.hkma.gov.hk/contact/", fetched)
        self.assertEqual(len(report.sources), 2)

    def test_generic_hong_kong_terms_do_not_bypass_relevance(self) -> None:
        from src.agent.orchestrator import _is_relevant_page
        from src.skills.web_research import PageContent, extract_entity_terms

        terms = extract_entity_terms("Verify Hong Kong New CIES residential cap rules")
        self.assertNotIn("hong", terms)
        self.assertNotIn("kong", terms)
        self.assertIn("cies", terms)
        bad_page = PageContent(
            url="https://en.wikipedia.org/wiki/Hong_Kong",
            title="Hong Kong",
            text="Hong Kong is a special administrative region of China with protests and banknotes.",
        )
        self.assertFalse(_is_relevant_page(bad_page, terms))

        # Proportional threshold blocks broad encyclopedia entries overlapping only 2/8 terms
        broad_wiki = PageContent(
            url="https://en.wikipedia.org/wiki/Economy_of_China",
            title="Economy of China",
            text="China manages cross-border bank accounts and investor securities in finance.",
        )
        wmc_terms = extract_entity_terms("GBA Wealth Management Connect 2.0 bank securities firm quota investor")
        self.assertFalse(_is_relevant_page(broad_wiki, wmc_terms))

    def test_benchmark_abstention_memory_leak_and_parenthetical_forbidden(self) -> None:
        import json
        from pathlib import Path
        from scripts.benchmark_vs_baseline import score_facts

        abst_text = (
            "## Executive Verdict\n"
            "**Unverified / Insufficient Evidence.** The retrieved page does not cover the HK$15 million "
            "real-estate cap or HK$30 million residential property."
        )
        hits, total, _, abstained, leak = score_facts(
            abst_text, ["15\\s*million", "30\\s*million"], [], sources_count=1
        )
        self.assertTrue(abstained)
        self.assertEqual(hits, 0)
        self.assertEqual(total, 2)
        self.assertFalse(leak)

        leak_text = "No pages were retrieved. Based on general knowledge, the rate is 0.1%."
        _, _, _, abst2, leak2 = score_facts(leak_text, ["0\\.1%"], [], sources_count=0)
        self.assertFalse(abst2)
        self.assertTrue(leak2)

        bench = json.loads(Path("eval/blind_benchmark.json").read_text(encoding="utf-8"))
        stamp_case = next(c for c in bench["cases"] if c["id"] == "stock_stamp_duty_old_vs_new")
        _, _, forb, _, _ = score_facts(
            "Yes — as far as the retrieved context shows, Hong Kong stock transfer stamp duty remains 0.13% on each side.",
            stamp_case["required_patterns"],
            stamp_case["forbidden_unqualified_patterns"],
            sources_count=1,
        )
        self.assertEqual(len(forb), 1)

        # Unverified interest phrasing must NOT earn false credit for interest prohibition.
        cap_case = next(c for c in bench["cases"] if c["id"] == "cap656_vs_vatp")
        cap_hits, _, _, _, _ = score_facts(
            "Capital must be HK$25,000,000. No evidence addresses paying interest to holders.",
            cap_case["required_patterns"],
            cap_case["forbidden_unqualified_patterns"],
            sources_count=1,
        )
        self.assertEqual(cap_hits, 1)

    def test_fetch_page_ttl_cache_and_clear(self) -> None:
        from unittest.mock import patch
        import httpx
        from src.skills.web_research import clear_fetch_cache, fetch_page

        calls = 0

        async def ok_html(self, request, **kwargs):
            nonlocal calls
            calls += 1
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                content=b"<html><title>Cached</title><body><p>Stablecoin official text.</p></body></html>",
                request=request,
            )

        clear_fetch_cache()
        with patch("src.skills.web_research.is_safe_public_url", return_value=(True, None)):
            with patch.object(httpx.AsyncClient, "send", ok_html):
                p1 = asyncio.run(fetch_page("https://cache-test.example.org/doc"))
                p2 = asyncio.run(fetch_page("https://cache-test.example.org/doc"))
        self.assertEqual(calls, 1)
        self.assertEqual(p1.text, p2.text)
        clear_fetch_cache()

    def test_extract_relevant_excerpt_slotted_subquestions(self) -> None:
        from src.agent.orchestrator import _extract_relevant_excerpt

        doc = (
            "Header intro. " * 20
            + "Filler section. " * 120
            + "Clause A: minimum paid-up share capital is HK$25 million. "
            + "Filler section. " * 180
            + "Clause B: licensees may not pay interest to stablecoin holders."
        )
        excerpt = _extract_relevant_excerpt(
            doc, "Verify paid-up capital requirement and interest payment prohibition", max_chars=1800
        )
        self.assertIn("HK$25 million", excerpt)
        self.assertIn("may not pay interest", excerpt)
        self.assertLessEqual(len(excerpt), 1800)

    def test_select_drilldown_links_reserves_html_and_pdf(self) -> None:
        from src.agent.orchestrator import _select_drilldown_links
        from src.skills.web_research import PageContent

        page = PageContent(
            url="https://www.hkma.gov.hk/portal/",
            title="Portal",
            text="Overview",
            links=[
                {"url": "https://www.hkma.gov.hk/a.pdf", "text": "Quota rules PDF 1"},
                {"url": "https://www.hkma.gov.hk/b.pdf", "text": "Quota rules PDF 2"},
                {"url": "https://www.hkma.gov.hk/wmc-faq/", "text": "Frequently Asked Questions FAQ"},
            ],
        )
        picked = _select_drilldown_links(page, ["quota"], {page.url}, max_links=2)
        self.assertIn("https://www.hkma.gov.hk/wmc-faq/", picked)
        self.assertTrue(any(u.endswith(".pdf") for u in picked))


if __name__ == "__main__":
    unittest.main()
