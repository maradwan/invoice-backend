"""Exact queries over extracted invoices. Totals are computed here, never by the model."""
import re
from typing import Any, Dict, List, Optional

ITEMS_PER_CHUNK = 30


def _section(data: Dict[str, Any], name: str) -> Dict[str, Any]:
    value = data.get(name)
    return value if isinstance(value, dict) else {}


def _number(value: Any) -> Optional[float]:
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"-?\d+(?:\.\d+)?", str(value or "").replace(",", ""))
    return float(match.group(0)) if match else None


def normalize(documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Turn MongoDB image documents into flat invoice records."""
    records = []
    for document in documents:
        results = document.get("processing_result")
        for data in (results.values() if isinstance(results, dict) else []):
            if not isinstance(data, dict):
                continue
            details = _section(data, "invoice_details")
            vendor = _section(data, "vendor")
            summary = _section(data, "invoice_summary")
            items = data.get("items")
            records.append({
                "filename": document.get("filename"),
                "invoice_number": details.get("invoice_number"),
                "date": details.get("date"),
                "vendor": vendor.get("name"),
                "vendor_vat_number": vendor.get("vat_number"),
                "total": _number(summary.get("total")),
                "tax": _number(summary.get("tax")),
                "subtotal": _number(summary.get("subtotal")),
                "discount": _number(summary.get("discount")),
                "currency": summary.get("currency"),
                "payment_terms": summary.get("payment_terms"),
                "notes": summary.get("notes"),
                "items": [item for item in items if isinstance(item, dict)] if isinstance(items, list) else [],
            })
    return records


def filter_invoices(records, vendor: str = "", date_from: str = "", date_to: str = ""):
    """Return (matches, number left out because they have no usable date)."""
    matches, undated = [], 0
    for record in records:
        if vendor and vendor.casefold() not in str(record["vendor"] or "").casefold():
            continue
        if date_from or date_to:
            date = str(record["date"] or "")
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
                undated += 1
                continue
            if (date_from and date < date_from) or (date_to and date > date_to):
                continue
        matches.append(record)
    return matches, undated


def total_spend(records, vendor: str = "", date_from: str = "", date_to: str = ""):
    matches, undated = filter_invoices(records, vendor, date_from, date_to)
    totals: Dict[str, Dict[str, Any]] = {}
    without_total = 0
    for record in matches:
        if record["total"] is None:
            without_total += 1
            continue
        currency = str(record["currency"] or "unknown").strip().upper()
        entry = totals.setdefault(currency, {"total": 0.0, "tax": 0.0, "invoices": 0})
        entry["total"] = round(entry["total"] + record["total"], 2)
        entry["tax"] = round(entry["tax"] + (record["tax"] or 0.0), 2)
        entry["invoices"] += 1
    return {
        "totals_by_currency": totals,
        "left_out_without_total": without_total,
        "left_out_without_date": undated,
    }


def to_chunks(record: Dict[str, Any]) -> List[str]:
    """Text to embed. Each chunk repeats the header so it makes sense on its own."""
    header = "\n".join(
        f"{label}: {record[key]}"
        for label, key in (
            ("File", "filename"), ("Invoice number", "invoice_number"), ("Date", "date"),
            ("Vendor", "vendor"), ("Total", "total"), ("Currency", "currency"),
            ("Payment terms", "payment_terms"), ("Notes", "notes"),
        )
        if record.get(key) not in (None, "")
    )
    lines = [
        f"- {item.get('description')} | quantity {item.get('quantity')} {item.get('unit') or ''}"
        f" | unit price {item.get('unit_price')} | total {item.get('total')}"
        for item in record["items"]
    ]
    groups = [lines[i:i + ITEMS_PER_CHUNK] for i in range(0, len(lines), ITEMS_PER_CHUNK)] or [[]]
    return [header + ("\nItems:\n" + "\n".join(group) if group else "") for group in groups]
