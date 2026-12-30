"""Tolerant parsers: the internal JSON schema is undocumented, so we search for known key candidates.
If 10bis renames a field, add the new name first in the matching candidate list."""
import json
import threading
from datetime import datetime
from typing import Any, Iterable

import settings

BALANCE_KEYS = ["budgetBalance", "monthlyBudgetBalance", "remainingBudget", "availableBalance", "balance", "Balance"]
BUDGET_KEYS = ["monthlyBudget", "budget", "totalBudget", "dailyBudget"]
USAGE_KEYS = ["usage", "monthlyUsage", "totalUsage", "usedBudget"]
ORDER_LIST_KEYS = ["orderList", "orders", "transactions", "transactionList"]
ORDER_ID_KEYS = ["orderId", "OrderId", "transactionId", "id"]
ORDER_DATE_KEYS = ["orderDateStr", "orderDate", "date", "transactionDate", "OrderDate"]
ORDER_NAME_KEYS = ["restaurantName", "resName", "name", "description", "RestaurantName"]
ORDER_AMOUNT_KEYS = ["total", "totalAmount", "price", "amount", "Total"]
BARCODE_FLAG_KEYS = ["isBarCodeOrder", "isBarcodeOrder", "barcode", "barCode", "barCodeNumber"]


def _walk(obj: Any) -> Iterable[tuple[str, Any]]:
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k, v
            yield from _walk(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from _walk(item)


def find_first(obj: Any, keys: list[str], want=(int, float, str)) -> Any:
    lowered = [k.lower() for k in keys]
    hits: dict[int, Any] = {}
    for k, v in _walk(obj):
        if k.lower() in lowered and isinstance(v, want) and not isinstance(v, bool):
            hits.setdefault(lowered.index(k.lower()), v)
    return hits[min(hits)] if hits else None


def _num(v: Any) -> float | None:
    try:
        return round(float(str(v).replace("₪", "").replace(",", "").strip()), 2)
    except (TypeError, ValueError):
        return None


def _monthly_moneycard_balance(payloads: tuple) -> Any:
    for payload in payloads:
        try:
            return payload["Data"]["moneycards"][0]["balance"]["monthly"]
        except (KeyError, IndexError, TypeError):
            continue
    return None


def parse_balance(*payloads: dict) -> dict:
    merged = {"payloads": list(payloads)}
    balance = _num(_monthly_moneycard_balance(payloads))
    if balance is None:
        balance = _num(find_first(merged, BALANCE_KEYS))
    budget = _num(find_first(merged, BUDGET_KEYS))
    usage = _num(find_first(merged, USAGE_KEYS))
    if balance is None and budget is not None and usage is not None:
        balance = round(budget - usage, 2)
    return {"balance": balance, "budget": budget, "usage": usage, "found": balance is not None}


def parse_orders(payload: dict) -> list[dict]:
    orders = find_first(payload, ORDER_LIST_KEYS, want=(list,)) or []
    out = []
    for o in orders:
        if not isinstance(o, dict):
            continue
        name = str(find_first(o, ORDER_NAME_KEYS) or "")
        out.append({
            "id": str(find_first(o, ORDER_ID_KEYS) or ""),
            "restaurant_id": o.get("restaurantId") or o.get("resId"),
            "date": _fmt_date(find_first(o, ORDER_DATE_KEYS)),
            "name": name,
            "amount": _num(find_first(o, ORDER_AMOUNT_KEYS)),
            "is_voucher": _is_voucher(o, name),
        })
    return out


def _is_voucher(order: dict, name: str) -> bool:
    # "terminal" is a payment at a shop's till: money already spent, even if the shop's name matches.
    if str(order.get("orderType", "")).lower() == "terminal":
        return False
    if any(kw.lower() in name.lower() for kw in settings.VOUCHER_KEYWORDS):
        return True
    return any(bool(v) for k, v in order.items() if k in BARCODE_FLAG_KEYS)


def _fmt_date(v: Any) -> str:
    if v is None:
        return ""
    s = str(v)
    if s.startswith("/Date("):
        millis = s[6:].split(")")[0].split("+")[0]
        if millis.isdigit():
            return datetime.fromtimestamp(int(millis) / 1000).strftime("%Y-%m-%d")
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y"):
        try:
            return datetime.strptime(s[:19], fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return s


def parse_voucher_card(card: Any, total: float | None) -> dict | None:
    """Status of a voucher card. It can be partly used, so 10bis's current balance is what is left."""
    balance = _num(card.get("balance")) if isinstance(card, dict) else None
    if balance is None:
        return None
    amount = total if total is not None else balance
    number = str(card.get("cardNumber") or "")
    voucher = {"used": balance <= 0, "amount": amount, "remaining": balance,
               "valid_until": "", "barcode": number, "barcode_img": ""}
    return {"amount": amount, "used": round(max(amount - balance, 0), 2), "remaining": balance,
            "fully_used": balance <= 0, "valid_until": "", "barcode": number, "barcode_img": "",
            "vouchers": [voucher]}


def parse_barcode_status(payload: dict) -> dict | None:
    """Direct status from GetOrderBarcode. Returns None if the payload has no voucher data."""
    vouchers = (payload.get("Data") or {}).get("Vouchers") if isinstance(payload, dict) else None
    if not vouchers:
        return None
    amount = sum(_num(v.get("Amount")) or 0 for v in vouchers)
    unused = [v for v in vouchers if not v.get("Used")]
    first = unused[0] if unused else vouchers[0]
    return {
        "amount": round(amount, 2),
        "used": round(amount - sum(_num(v.get("Amount")) or 0 for v in unused), 2),
        "remaining": round(sum(_num(v.get("Amount")) or 0 for v in unused), 2),
        "fully_used": not unused,
        "valid_until": str(first.get("ValidDate") or ""),
        "barcode": str(first.get("BarCodeNumber") or ""),
        "barcode_img": str(first.get("BarCodeImgUrl") or "") if unused else "",
        # One entry per voucher in the order; a barcode image is kept only for unused ones.
        "vouchers": [{
            "used": bool(v.get("Used")),
            "amount": _num(v.get("Amount")) or 0,
            "remaining": 0 if v.get("Used") else _num(v.get("Amount")) or 0,
            "valid_until": str(v.get("ValidDate") or ""),
            "barcode": str(v.get("BarCodeNumber") or ""),
            "barcode_img": "" if v.get("Used") else str(v.get("BarCodeImgUrl") or ""),
        } for v in vouchers],
    }


class StatusCache:
    """Last known status of each voucher, to show the list at once. Fully used vouchers never change,
    so those are not requested from 10bis again."""

    def __init__(self, path=settings.STATUS_CACHE_FILE) -> None:
        self._path = path
        try:
            self._data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._data = {}

    def get(self, order_id: str) -> dict | None:
        return self._data.get(order_id)

    def put(self, order_id: str, status: dict) -> None:
        self._data[order_id] = status

    def save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(self._data, ensure_ascii=False), encoding="utf-8")


class Ledger:
    """Local record of how much of each voucher you already spent at the supermarket.
    10bis does not reliably expose partial-use balance of supermarket vouchers, so this is tracked by you."""

    def __init__(self, path=settings.LEDGER_FILE) -> None:
        self._path = path
        self._lock = threading.Lock()

    def load(self) -> dict:
        try:
            return json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except ValueError:
            # Keep the broken file for manual recovery rather than silently overwriting it.
            self._path.rename(self._path.with_suffix(".corrupt.json"))
            return {}

    def set_usage(self, order_id: str, used: float, note: str = "") -> dict:
        with self._lock:
            data = self.load()
            data[order_id] = {"used": round(used, 2), "note": note, "updated": datetime.now().isoformat(timespec="seconds")}
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self._path)
            return data[order_id]

    def annotate(self, vouchers: list[dict]) -> list[dict]:
        """Fills used/remaining from your manual entries, only for vouchers 10bis gave no status for."""
        data = self.load()
        for v in vouchers:
            if v.get("source") != "manual":
                continue
            entry = data.get(v["id"], {})
            v["used"] = entry.get("used", 0.0)
            v["note"] = entry.get("note", "")
            v["remaining"] = round((v["amount"] or 0) - v["used"], 2)
        return vouchers
