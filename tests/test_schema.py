import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from invoice_schema import INVOICE_SCHEMA


def test_required_fields_are_defined():
    """Strict providers such as Gemini reject a schema that requires unknown fields."""

    def check(node, path):
        properties = node.get("properties", {})
        missing = set(node.get("required", [])) - set(properties)
        assert not missing, f"{path} requires undefined {missing}"
        for name, child in properties.items():
            check(child, f"{path}.{name}")
        if "items" in node:
            check(node["items"], f"{path}[]")

    check(INVOICE_SCHEMA, "invoice")
