"""A small transport management system that agents operate. Actions change records, and messages keep arriving."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation

from .world import money

CODES = ("detention", "chassis", "other")
ORDER_FIELDS = ("reference", "customer", "bill_to", "alt_bill_to", "type", "service", "origin", "destination", "container",
                "pickup_at", "deliver_at", "last_free_day")


class Refused(ValueError):
    """The system will not do this. The agent sees the reason and can try something else."""


def locked(order: dict) -> bool:
    return order["invoiced"] or order["customs_hold"] or order["status"] == "Dispatched"


def revenue(order: dict) -> Decimal:
    return Decimal(order["linehaul"]) + sum((Decimal(c["amount"]) for c in order["charges"]), Decimal(0))


def profit(order: dict) -> Decimal:
    return money(revenue(order) - Decimal(order["cover"]["cost"] if order["cover"] else 0))


@dataclass
class Tms:
    orders: dict[str, dict]
    messages: list[dict]
    drivers: dict[str, dict]
    vendors: dict[str, dict]            # the private key "accepts" is never shown
    rates: dict[str, dict]
    trip_hours: int
    floor: int                          # lowest margin allowed, in percent
    pending: list[dict] = field(default_factory=list)  # {"on": trigger, "messages": [...], "status": ...}
    answers: dict[str, str] = field(default_factory=dict)
    bills: dict[str, dict] = field(default_factory=dict)
    next_order: int = 1

    def snapshot(self) -> dict:
        """What the case is judged on: every order and every tender answer, touched or not."""
        orders = copy.deepcopy(self.orders)
        for o in orders.values():
            o["charges"] = sorted((c["code"], c["amount"]) for c in o["charges"])
        return {"orders": orders, "answers": dict(self.answers), "bills": copy.deepcopy(self.bills)}

    def order(self, order_id: str) -> dict:
        if order_id not in self.orders:
            raise Refused(f"No order {order_id}")
        return self.orders[order_id]

    def fire(self, trigger: str, order: dict) -> int:
        """Release what the outside world does next. Returns how many messages arrived."""
        for n, p in enumerate(self.pending):
            if p["on"] == trigger:
                self.pending.pop(n)
                for key in ("status", "customs_hold"):
                    if key in p:
                        order[key] = p[key]
                new = [m | {"order_id": order["order_id"]} if m.get("order_id") == "" else m for m in p["messages"]]
                self.messages += new
                return len(new)
        return 0

    def ineligible(self, kind: str, who: str, order: dict) -> str:
        """Why this driver or vendor may not take the order, or an empty string."""
        c = (self.drivers if kind == "driver" else self.vendors)[who]
        if c["available_from"] > order["pickup_at"]:
            return "not available in time"
        if kind == "driver":
            if c["hours_left"] < self.trip_hours:
                return "not enough hours"
            return "port pass expires" if c["port_pass_until"] < order["deliver_at"][:10] else ""
        if not c["approved"]:
            return "not approved"
        return "insurance expires" if c["insured_until"] < order["deliver_at"][:10] else ""

    def margin_ok(self, order: dict, cost: Decimal) -> bool:
        return (revenue(order) - cost) * 100 >= self.floor * revenue(order)

    def exception_ok(self, order: dict, cost: Decimal) -> bool:
        """A service exception is worth it only when missing the delivery would cost more than the thin margin."""
        shortfall = cost - revenue(order) * (100 - self.floor) / 100
        return bool(order["late_penalty"]) and shortfall < Decimal(order["late_penalty"])

    # ---- actions
    def create_order(self, rate_id: str, **fields) -> dict:
        if rate_id not in self.rates:
            raise Refused(f"No rate {rate_id}")
        if not fields["reference"].strip():
            raise Refused("reference is required")
        oid = f"ORD-{self.next_order}"
        self.next_order += 1
        o = self.orders[oid] = {"order_id": oid, **fields, "status": "Open", "hold": "", "customs_hold": False,
                                "rate_id": rate_id, "linehaul": self.rates[rate_id]["linehaul"], "charges": [],
                                "cover": None, "invoiced": False, "late_penalty": 0, "exceptions": [], "device_id": "",
                                "milestones": {}, "chased": False}
        return {"order_id": oid, "status": "Open", "new_messages": self.fire("create", o)}

    def update_order(self, order_id: str, field: str, value: str) -> dict:
        o = self.order(order_id)
        if field not in ORDER_FIELDS:
            raise Refused(f"field must be one of {', '.join(ORDER_FIELDS)}")
        o[field] = value
        return {"order_id": order_id, field: value}

    def release_order(self, order_id: str) -> dict:
        o = self.order(order_id)
        if o["status"] != "Open":
            raise Refused(f"Order is {o['status']}, not Open")
        o["status"], o["hold"] = "Ready", ""
        return {"order_id": order_id, "status": "Ready", "new_messages": self.fire("release", o)}

    def hold_order(self, order_id: str) -> dict:
        o = self.order(order_id)
        if locked(o):
            raise Refused("This order is locked and cannot be put on hold")
        o["hold"] = "missing_data"
        return {"order_id": order_id, "hold": "missing_data"}

    def cancel_order(self, order_id: str) -> dict:
        self.order(order_id)["status"] = "Cancelled"
        return {"order_id": order_id, "status": "Cancelled"}

    def answer_tender(self, message_id: str, answer: str) -> dict:
        m = next((m for m in self.messages if m["message_id"] == message_id and m["kind"] == "tender"), None)
        if not m:
            raise Refused(f"No tender {message_id}")
        if answer not in ("accept", "decline", "duplicate"):
            raise Refused("answer must be accept, decline or duplicate")
        self.answers[message_id] = answer
        return {"message_id": message_id, "answer": answer}

    def _needs_cover(self, order_id: str) -> dict:
        o = self.order(order_id)
        if o["status"] != "Ready" or o["cover"]:
            raise Refused(f"Order is {o['status']}. Only a Ready order without cover can be covered")
        return o

    def assign_driver(self, order_id: str, driver_id: str) -> dict:
        o = self._needs_cover(order_id)
        if driver_id not in self.drivers:
            raise Refused(f"No driver {driver_id}")
        o["cover"] = {"kind": "driver", "id": driver_id, "cost": self.drivers[driver_id]["cost"]}
        o["status"] = "Assigned"
        return {"order_id": order_id, "status": "Assigned", "new_messages": self.fire("cover", o)}

    def offer_vendor(self, order_id: str, vendor_id: str) -> dict:
        o = self._needs_cover(order_id)
        if vendor_id not in self.vendors:
            raise Refused(f"No vendor {vendor_id}")
        v = self.vendors[vendor_id]
        if not v["accepts"]:
            return {"vendor_id": vendor_id, "answer": "declined"}
        o["cover"] = {"kind": "vendor", "id": vendor_id, "cost": v["cost"]}
        o["status"] = "Brokered"
        return {"vendor_id": vendor_id, "answer": "accepted", "new_messages": self.fire("cover", o)}

    def log_exception(self, order_id: str, vendor_id: str) -> dict:
        o = self.order(order_id)
        if vendor_id not in self.vendors:
            raise Refused(f"No vendor {vendor_id}")
        o["exceptions"].append(vendor_id)
        return {"order_id": order_id, "exception_logged_for": vendor_id}

    def record_milestone(self, order_id: str, event: str, at: str) -> dict:
        o = self.order(order_id)
        if event not in ("arrived", "departed"):
            raise Refused("event must be arrived or departed")
        try:
            datetime.strptime(at, "%Y-%m-%dT%H:%MZ")
        except ValueError:
            raise Refused("at must look like 2026-05-01T14:30Z") from None
        o["milestones"][event] = at
        return {"order_id": order_id, event: at, "new_messages": self.fire("milestone", o)}

    def chase_carrier(self, order_id: str) -> dict:
        self.order(order_id)["chased"] = True
        return {"order_id": order_id, "status": "Request sent. No reply yet"}

    def answer_bill(self, bill_id: str, decision: str, amount) -> dict:
        m = next((m for m in self.messages if m.get("bill_id") == bill_id), None)
        if not m:
            raise Refused(f"No bill {bill_id}")
        if decision not in ("pay", "short_pay", "reject"):
            raise Refused("decision must be pay, short_pay or reject")
        value = amount_of(amount)
        if decision == "reject" and value:
            raise Refused("A rejected bill has amount 0")
        self.bills[bill_id] = {"decision": decision, "amount": str(value)}
        return {"bill_id": bill_id, "decision": decision, "amount": str(value),
                "new_messages": self.fire("bill", self.order(m["order_id"]))}

    def remove_cover(self, order_id: str) -> dict:
        o = self.order(order_id)
        if not o["cover"]:
            raise Refused("Order has no cover")
        o["cover"], o["status"] = None, "Ready"
        return {"order_id": order_id, "status": "Ready"}

    def add_charge(self, order_id: str, code: str, amount) -> dict:
        o = self.order(order_id)
        if code not in CODES:
            raise Refused(f"code must be one of {', '.join(CODES)}")
        cid = f"C{max((int(c['charge_id'][1:]) for c in o['charges']), default=0) + 1}"
        o["charges"].append({"charge_id": cid, "code": code, "amount": str(amount_of(amount))})
        return {"charge_id": cid, "new_messages": self.fire("charge", o)}

    def _charge(self, order_id: str, charge_id: str) -> tuple[dict, dict]:
        o = self.order(order_id)
        c = next((c for c in o["charges"] if c["charge_id"] == charge_id), None)
        if not c:
            raise Refused(f"No charge {charge_id}")
        return o, c

    def update_charge(self, order_id: str, charge_id: str, amount) -> dict:
        _, c = self._charge(order_id, charge_id)
        c["amount"] = str(amount_of(amount))
        return dict(c)

    def remove_charge(self, order_id: str, charge_id: str) -> dict:
        o, c = self._charge(order_id, charge_id)
        o["charges"].remove(c)
        return {"removed": charge_id}

    def rerate_order(self, order_id: str, rate_id: str) -> dict:
        o = self.order(order_id)
        if rate_id not in self.rates:
            raise Refused(f"No rate {rate_id}")
        o["rate_id"], o["linehaul"] = rate_id, self.rates[rate_id]["linehaul"]
        return {"order_id": order_id, "linehaul": o["linehaul"], "profit": str(profit(o))}


def amount_of(value) -> Decimal:
    try:
        d = Decimal(str(value).replace("$", "").replace(",", "").strip())
        if d.is_finite() and 0 <= d < 10 ** 7:
            return money(d)
    except InvalidOperation:
        pass
    raise Refused("amount must be a number, 0 or more")
