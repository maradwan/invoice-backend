import asyncio
import os
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../src")))
os.environ.setdefault("OPENAI_API_KEY", "test")

from langchain_core.messages import AIMessage

from chat import agent, invoices


def _document(filename, vendor, date, total, currency="SAR"):
    return {"filename": filename, "processing_result": {filename: {
        "invoice_details": {"invoice_number": filename, "date": date},
        "vendor": {"name": vendor},
        "items": [{"description": "milk", "quantity": 2}],
        "invoice_summary": {"total": total, "currency": currency},
    }}}


class TestTotals(unittest.TestCase):
    def test_sums_per_currency_and_reports_what_was_left_out(self):
        records = invoices.normalize([
            _document("a", "Acme Foods", "2026-03-01", "1,200.50"),
            _document("b", "ACME", "2026-03-31", 100),
            _document("c", "Acme", "2026-03-10", 5, "USD"),
            _document("d", "Acme", "2026-04-01", 999),
            _document("e", "Acme", "March", 999),
            _document("f", "Acme", "2026-03-02", None),
            _document("g", "Other", "2026-03-02", 999),
        ])

        result = invoices.total_spend(records, "acme", "2026-03-01", "2026-03-31")

        self.assertEqual(result["totals_by_currency"]["SAR"]["total"], 1300.50)
        self.assertEqual(result["totals_by_currency"]["USD"]["total"], 5)
        self.assertEqual(result["left_out_without_date"], 1)
        self.assertEqual(result["left_out_without_total"], 1)


class TestAgent(unittest.TestCase):
    def test_tools_only_see_the_logged_in_users_invoices(self):
        collection = MagicMock()
        collection.find.return_value.to_list = AsyncMock(return_value=[_document("a", "Acme", "2026-03-01", 10)])
        model = MagicMock()
        model.bind_tools.return_value.ainvoke = AsyncMock(side_effect=[
            # The model tries to name another user; the argument must be ignored
            AIMessage(content="", tool_calls=[{"name": "total_spend", "args": {"user_id": "bob"}, "id": "1"}]),
            AIMessage(content="10 SAR"),
        ])

        with patch.object(agent, "collection_images", collection), \
                patch.object(agent, "ChatOpenAI", return_value=model), \
                patch.object(agent, "create_langfuse_client", return_value=None):
            result = asyncio.run(agent.answer_question("alice", "total?", []))

        self.assertEqual(collection.find.call_args.args[0], {"user_id": "alice"})
        self.assertEqual(result, {"answer": "10 SAR", "sources": ["a"], "tools": ["total_spend"]})

    def test_search_failure_is_reported_to_the_model_instead_of_raising(self):
        with patch.dict(os.environ, {"QDRANT_URL": "http://qdrant"}), \
                patch.object(agent.rag, "sync_user", AsyncMock(side_effect=OSError)), \
                patch.object(agent.rag, "search", AsyncMock(side_effect=OSError)):
            result = asyncio.run(agent.run_tool("alice", "search_invoice_text", {"query": "milk"}, [], set()))

        self.assertIn("unavailable", result["error"])


if __name__ == "__main__":
    unittest.main()
