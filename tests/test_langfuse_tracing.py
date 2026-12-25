import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))
os.environ.setdefault("OPENAI_API_KEY", "test")

import invoice_processor
from core import langfuse_observability


class TestLangfuseTracing(unittest.TestCase):
    def test_failed_llm_call_is_marked_as_error_and_closed(self):
        client = MagicMock(spec=["trace", "score"])
        generation = client.trace.return_value.generation.return_value
        processor = invoice_processor.InvoiceProcessor()
        processor.model = MagicMock()
        processor.model.invoke.side_effect = TimeoutError("secret invoice text")

        with tempfile.NamedTemporaryFile(suffix=".png") as image, \
                patch.object(invoice_processor, "create_langfuse_client", return_value=client):
            image.write(b"not a real image")
            image.flush()
            with self.assertRaises(TimeoutError):
                processor.process_invoice(image.name)

        generation.end.assert_called_once_with(level="ERROR", status_message="TimeoutError")
        generation.update.assert_not_called()

    def test_usage_and_cost_are_sent_in_the_v2_shape(self):
        generation = MagicMock()

        invoice_processor._update_langfuse_observation(
            generation,
            response={},
            usage={"prompt_tokens": 1000, "completion_tokens": 200, "total_tokens": 1200},
            estimated_cost_usd=0.008,
            metadata={},
        )

        self.assertEqual(
            generation.end.call_args.kwargs["usage"],
            {"input": 1000, "output": 200, "total": 1200, "unit": "TOKENS", "total_cost": 0.008},
        )
        generation.update.assert_not_called()

    def test_client_is_created_once(self):
        with patch.object(langfuse_observability, "_client", None), \
                patch.object(langfuse_observability, "_new_langfuse_client") as factory:
            first = langfuse_observability.create_langfuse_client()
            second = langfuse_observability.create_langfuse_client()

        self.assertIs(first, second)
        factory.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
