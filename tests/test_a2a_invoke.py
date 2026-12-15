import unittest
from dataclasses import asdict

from fastapi.testclient import TestClient

from src.app import app
from src.demo_cases import DEMO_SCENARIOS


class AgentInvokeTests(unittest.TestCase):
    client = TestClient(app)
    path = "/api/v1/agent/invoke"
    case = DEMO_SCENARIOS[0]

    def test_default_json(self):
        response = self.client.post(self.path, json={"query": self.case.label})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["reference"], "AC-BF-1054")
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["mode"], "demo_replay")
        self.assertGreater(data["conflict_count"], 0)
        self.assertEqual(data["mcp_calls"], len(self.case.sources))
        self.assertEqual(data["tier_summary"], {"tier_1": 3, "tier_2": 0, "tier_3": 1})
        self.assertEqual(data["sources"], self.case.sources)
        self.assertEqual(data["report_markdown"], self.case.report_markdown)

    def test_markdown_by_topic(self):
        response = self.client.post(self.path, json={"topic": self.case.label, "output_format": "markdown"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/markdown", response.headers["content-type"])
        self.assertEqual(response.text, self.case.report_markdown)

    def test_invalid_request(self):
        for body in ({}, {"query": self.case.topic, "output_format": "html"}):
            self.assertEqual(self.client.post(self.path, json=body).status_code, 422)

    def test_demo_detail(self):
        for case in DEMO_SCENARIOS:
            response = self.client.get(f"/api/demo-cases/{case.id}")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), asdict(case))
        self.assertEqual(self.client.get("/api/demo-cases/missing").status_code, 404)

    def test_manifest(self):
        endpoints = self.client.get("/agent-manifest.json").json()["endpoints"]
        self.assertEqual(endpoints["agent_invoke"], {"method": "POST", "path": self.path})
        self.assertEqual(endpoints["demo_case_detail"], {"method": "GET", "path": "/api/demo-cases/{case_id}"})
