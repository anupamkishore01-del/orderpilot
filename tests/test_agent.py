import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import orderpilot as op
import storage
from evaluate import evaluate


class Orders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = op.build_agent()

    def test_fixture_contract(self):
        _, scores, misses = evaluate()
        self.assertEqual(scores["all"], 30)
        self.assertFalse(misses)

    def test_ambiguous(self):
        result = op.ask(self.graph, "Compare OP101 to OP105")
        self.assertEqual(result["tools"], [])
        self.assertEqual(result["decision"], "ask_id")

    def test_unknown(self):
        result = op.ask(self.graph, "Where is OP888?")
        self.assertEqual(result["tools"], ["get_order"])
        self.assertEqual(result["decision"], "escalate")

    def test_one_day(self):
        result = op.ask(op.build_agent(today=date(2026, 6, 14)), "ETA op102?")
        self.assertIn("1 day late", result["answer"])

    def test_long_delay(self):
        result = op.ask(op.build_agent(today=date(2026, 6, 16)), "OP105 status")
        self.assertEqual(result["policy"], "P5")
        self.assertEqual(result["decision"], "escalate")

    def test_mismatch(self):
        with patch("storage.retrieve_policy", return_value={"id": "P4"}):
            result = op.ask(self.graph, "OP101 status")
            self.assertIsNone(result["policy"])
            self.assertEqual(result["decision"], "escalate")

    def test_timeout(self):
        with patch("storage.get_order", side_effect=TimeoutError):
            self.assertEqual(op.ask(self.graph, "OP101 status")["decision"], "escalate")

    def test_unsupported(self):
        for msg in [
            "Cancel OP103",
            "Change my address for OP101",
            "OP102 says delivered",
        ]:
            self.assertEqual(op.ask(self.graph, msg)["decision"], "escalate")

    def test_model_guard(self):
        for bad in [
            {"clauses": ["Refund issued."], "citation": "P3", "decision": "DRAFT"},
            {"clauses": [], "citation": "P5", "decision": "DRAFT"},
            None,
        ]:
            result = op.ask(op.build_agent(writer=lambda ctx: bad), "Refund OP101")
            self.assertIsNone(result["policy"])
            self.assertEqual(result["decision"], "escalate")

    def test_review_queue(self):
        with tempfile.TemporaryDirectory() as d:
            q = Path(d) / "queue.sqlite"
            graph = op.build_agent(queue=q)
            op.ask(graph, "OP101 status")
            row = op.ask(graph, "Refund OP104")
            self.assertEqual([e["ref"] for e in storage.reviews(q)], [row["review_id"]])
            self.assertNotIn("Refund OP104", str(storage.reviews(q)))

    def test_olist(self):
        with tempfile.TemporaryDirectory() as d:
            src, db = Path(d) / "orders.csv", Path(d) / "orders.sqlite"
            oid = "a" * 32
            src.write_text(
                "order_id,order_status,order_estimated_delivery_date,order_delivered_customer_date\n"
                + oid
                + ",delivered,2018-03-19,2018-03-15 09:21:00\n"
            )
            self.assertEqual(storage.import_olist(src, db), 1)
            graph = op.build_agent(db)
            self.assertEqual(op.ask(graph, "Where is " + oid)["policy"], "P6")
            self.assertEqual(op.ask(graph, "I never received " + oid)["policy"], "P4")
            with self.assertRaises(FileExistsError):
                storage.import_olist(src, db)

    def test_sdk_without_network(self):
        try:
            from google import genai
            from google.genai.types import GenerateContentResponse
        except ImportError:
            self.skipTest("optional SDK")
        client = genai.Client(api_key="offline-placeholder")

        def generate(**kwargs):
            prompt = kwargs["contents"]
            ctx = json.loads(prompt[prompt.index("{") :])
            self.assertNotIn("OP102", ctx["message"])
            value = {
                "decision": "DRAFT",
                "citation": ctx["id"],
                "clauses": ctx["mandatory"],
            }
            return GenerateContentResponse.model_validate(
                {"candidates": [{"content": {"parts": [{"text": json.dumps(value)}]}}]}
            )

        with patch.object(client.models, "generate_content", side_effect=generate):
            r = op.ask(op.build_agent(writer=op.gemini("test", client)), "ETA OP102")
            self.assertEqual(r.get("generator"), "gemini")
            self.assertIn("[P2]", r["answer"])
        client.close()
