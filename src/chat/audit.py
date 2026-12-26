"""Audit checks written in code, so the numbers are exact. The agent decides what to investigate."""
from collections import defaultdict
from typing import Any, Dict, List

from chat.invoices import _number

PRICE_CHANGE_PERCENT = 10


def _differs(a: float, b: float) -> bool:
    return abs(a - b) > max(0.5, 0.005 * abs(b))


def _text(value: Any) -> str:
    return " ".join(str(value or "").casefold().split())


def find_duplicates(records: List[Dict[str, Any]]):
    """Invoices from one vendor that share an invoice number or a total."""
    groups = defaultdict(list)
    for record in records:
        vendor = _text(record["vendor"])
        if not vendor:
            continue
        if record["invoice_number"]:
            groups[(vendor, "invoice number", _text(record["invoice_number"]))].append(record)
        if record["total"] is not None:
            groups[(vendor, "total", record["total"], _text(record["currency"]))].append(record)
    return [
        {
            "same": key[1],
            "invoices": [{k: r[k] for k in ("filename", "invoice_number", "date", "vendor", "total")} for r in group],
        }
        for key, group in groups.items() if len(group) > 1
    ]


def check_totals(records: List[Dict[str, Any]]):
    """Invoices whose numbers don't add up."""
    findings = []
    for record in records:
        total, subtotal, tax = record["total"], record["subtotal"], record["tax"]
        if total is None:
            continue
        discount = record["discount"] or 0.0
        problems = []
        # The subtotal may be before or after the discount
        if subtotal is not None and tax is not None \
                and _differs(subtotal + tax, total) and _differs(subtotal + tax - discount, total):
            problems.append(f"subtotal {subtotal} + tax {tax} (discount {discount}) is not total {total}")
        item_totals = [_number(item.get("total")) for item in record["items"]]
        if item_totals and None not in item_totals:
            items_sum = round(sum(item_totals), 2)
            if _differs(items_sum, total) and _differs(items_sum - discount, total):
                problems.append(f"items add up to {items_sum} but the total is {total}")
        if problems:
            findings.append({"filename": record["filename"], "vendor": record["vendor"], "problems": problems})
    return findings


def price_changes(records: List[Dict[str, Any]]):
    """Items whose latest unit price moved compared with the previous purchase from the same vendor."""
    history = defaultdict(list)
    for record in records:
        date = str(record["date"] or "")
        for item in record["items"]:
            price = _number(item.get("unit_price"))
            key = (_text(record["vendor"]), _text(item.get("description")), _text(item.get("unit")),
                   _text(record["currency"]))
            if date and price and key[0] and key[1]:
                history[key].append((date, price, record["filename"], item.get("description"), record["vendor"]))

    findings = []
    for purchases in history.values():
        purchases.sort(key=lambda p: p[0])
        latest = purchases[-1]
        earlier = [p for p in purchases if p[0] < latest[0]]
        if not earlier:
            continue
        previous = earlier[-1]
        percent = (latest[1] - previous[1]) / previous[1] * 100
        if abs(percent) >= PRICE_CHANGE_PERCENT:
            findings.append({
                "vendor": latest[4], "item": latest[3], "percent": round(percent, 1),
                "previous": {"price": previous[1], "date": previous[0], "filename": previous[2]},
                "latest": {"price": latest[1], "date": latest[0], "filename": latest[2]},
            })
    return sorted(findings, key=lambda f: f["percent"], reverse=True)


CHECKS = {
    "find_duplicates": find_duplicates,
    "check_totals": check_totals,
    "price_changes": price_changes,
}
