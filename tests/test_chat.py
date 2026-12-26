import asyncio
import os
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../src")))
os.environ.setdefault("OPENAI_API_KEY", "test")

from langchain_core.messages import AIMessage

from chat import agent, audit, invoices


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


class TestAudit(unittest.TestCase):
    def test_finds_duplicates_wrong_sums_and_price_increases(self):
        def record(name, date, total, price):
            document = _document(name, "Acme", date, total)
            data = document["processing_result"][name]
            data["invoice_details"]["invoice_number"] = "7" if total == 115 else name
            data["invoice_summary"].update(subtotal=100, tax=15)
            data["items"] = [{"description": "Milk", "quantity": 1, "unit_price": price}]
            return document

        records = invoices.normalize([
            record("a", "2026-01-01", 115, 50),
            record("b", "2026-01-01", 115, 50),
            record("c", "2026-02-01", 200, 65),
        ])

        duplicates = audit.find_duplicates(records)
        self.assertEqual({d["same"] for d in duplicates}, {"invoice number", "total"})
        self.assertEqual([f["filename"] for f in audit.check_totals(records)], ["c"])
        self.assertEqual([f["percent"] for f in audit.price_changes(records)], [30.0])

        # A date filter must still compare with purchases made before it
        result = asyncio.run(agent.run_tool("alice", "price_changes", {"date_from": "2026-02-01"}, records, set()))
        self.assertEqual(result["count"], 1)


class TestAgent(unittest.TestCase):
    def test_audit_skill_can_be_loaded(self):
        result = asyncio.run(agent.run_tool("alice", "load_skill", {"name": "invoice-audit"}, [], set()))

        self.assertIn("find_duplicates", result["instructions"])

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
