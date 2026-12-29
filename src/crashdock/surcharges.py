"""Fuel, duty, emergency surcharges and charging: the bills that moved most in 2025 and 2026.

Four use cases on the freight money engine, kept in their own track so that freight money scores still compare. The hard
part is rarely the sum. It is using the right index, the right date and the right log while the price is moving.
All rates, dates and index prices are invented.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from .families import DAY, HOUR, Family, Measured, started
from .world import iso, money

QUARTER = timedelta(minutes=15)


class FuelSurcharge(Measured):
    name, mode, kind = "fuel_surcharge", "fuel", "audit"
    clause, measured, governing = "Diesel surcharge", "index_price", "national_index"
    task = "Check this diesel surcharge invoice."

    def params(self, r):
        return {"base": r.choice(["1.20", "2.50", "3.00", "3.25"]), "mpg": r.choice(["6.0", "6.5", "7.0"])}

    def new_rate(self, r, p):
        return p | {"base": r.choice([b for b in ("1.20", "2.50", "2.75", "3.00", "3.25") if b != p["base"]])}

    def text(self, p):
        return (
            f"The diesel surcharge for each mile is the index price in dollars per gallon, less {p['base']} dollars, "
            f"divided by {p['mpg']} miles per gallon. The index price is the one published for the week of departure. A "
            "later index price does not change the surcharge. Round the total once, to the cent."
        )

    def facts(self, r, p, start):
        price = Decimal(r.randint(480, 650)) / 100
        later = price + Decimal(r.choice([-31, -18, 22, 37])) / 100
        return {
            "value": price,
            "wrong": price + Decimal(r.choice([19, 34, 52])) / 100,
            "start": start,
            "extra": [],
            "record": {"miles": r.randrange(180, 1900, 5)},
            "after": [("departed", start, {}), ("next_index_price", start + DAY * 7, {"usd_per_gallon": str(later)})],
        }

    def payload(self, value):
        return {"usd_per_gallon": str(value)}

    def amount(self, p, value, ctx):
        return money(max(value - Decimal(p["base"]), Decimal(0)) * ctx["record"]["miles"] / Decimal(p["mpg"]))


class ImportDuty(Family):
    name, mode, kind = "import_duty", "customs", "audit"
    clause, measured, governing = "Duty recharge", "entered", "customs_log"
    scope, paper = "clears imports for Tallow Home", "customs brokerage agreement"
    task = "Check this customs broker's duty invoice."

    def params(self, r):
        return {"rate": r.choice([3, 5, 8, 12]), "extra": r.choice([10, 15, 25])}

    def new_rate(self, r, p):
        return p | {"rate": r.choice([n for n in (3, 5, 6, 8, 12) if n != p["rate"]])}

    def text(self, p):
        return (
            f"We repay the broker for duty at {p['rate']} percent of the customs value. A temporary surcharge of "
            f"{p['extra']} percent of the customs value is added only if the goods were entered before the end date in "
            "the tariff notice. Goods entered on that date or later do not carry the surcharge."
        )

    def facts(self, r, p, start):
        ends = start.date() + DAY * 6
        gap, side = r.randint(0, 3), r.random() < 0.35
        before, after = start + DAY * (5 - gap), start + DAY * (6 + gap)
        value, wrong = (before, after) if side else (after, before)
        return {
            "value": value,
            "wrong": wrong,
            "record": {"customs_value_usd": r.randrange(8000, 95000, 250)},
            "ends": ends,
            "extra": [("arrived", start, {}), ("tariff_notice", start, {"surcharge_end_date": iso(ends)})],
        }

    def amount(self, p, value, ctx):
        share = p["rate"] + (p["extra"] if value.date() < ctx["ends"] else 0)
        return money(Decimal(ctx["record"]["customs_value_usd"]) * share / 100)


class TruckCharging(Family):
    name, mode, kind = "ev_charging", "electric", "audit"
    clause, measured, governing = "Charging and idle fee", "unplugged", "charger_log"
    scope, paper = "charges electric trucks for Tallow Home", "truck charging agreement"
    task = "Check this charging invoice for one of our electric drayage trucks."

    def params(self, r):
        return {"rate": r.choice([32, 38, 45, 52]), "idle": r.choice([8, 12, 15, 20]), "grace": r.choice([15, 30, 45])}

    def text(self, p):
        return (
            f"Energy costs {p['rate']} cents for each kilowatt hour. If the truck is still plugged in more than "
            f"{p['grace']} minutes after charging is complete, an idle fee of {p['idle']} dollars applies to each started "
            f"period of 15 minutes, counted from the end of those {p['grace']} minutes until the truck is unplugged."
        )

    def facts(self, r, p, start):
        full = start + timedelta(minutes=r.randint(55, 170))
        value = full + timedelta(minutes=r.choice([r.randint(3, p["grace"]), p["grace"] + r.randint(4, 130)]))
        return {
            "value": value,
            "wrong": value + timedelta(minutes=p["grace"]) + HOUR * r.randint(1, 2),
            "full": full,
            "record": {"energy_kwh": r.randint(140, 420)},
            "extra": [("plugged_in", start, {}), ("charge_complete", full, {})],
        }

    def amount(self, p, value, ctx):
        idle = started(value - ctx["full"] - timedelta(minutes=p["grace"]), QUARTER) * p["idle"]
        return money(Decimal(ctx["record"]["energy_kwh"] * p["rate"]) / 100 + idle)


class EmergencySurcharge(Family):
    name, mode, kind = "emergency_surcharge", "emergency", "audit"
    clause, measured, governing = "Ocean freight and emergency surcharge", "sailed", "port_log"
    task = "Check this ocean freight invoice, which includes an emergency surcharge."

    def params(self, r):
        return {
            "rate": r.choice([1450, 1800, 2200, 2650]),
            "extra": r.choice([300, 450, 600, 800]),
            "notice": r.choice([5, 7, 10]),
        }

    def new_rate(self, r, p):
        return p | {"rate": p["rate"] + r.choice([-150, 200, 350])}

    def text(self, p):
        return (
            f"Ocean freight is {p['rate']} dollars for each container. An emergency surcharge of {p['extra']} dollars for each"
            f" container applies only if the ship sailed at least {p['notice']} days after the date of the carrier's surcharge"
            " notice. A ship that sailed earlier does not carry the surcharge."
        )

    def facts(self, r, p, start):
        starts = start.date() + DAY * p["notice"]
        before, after = start + DAY * (p["notice"] - 1 - r.randint(0, 2)), start + DAY * (p["notice"] + r.randint(0, 2))
        value, wrong = (after, before) if r.random() < 0.35 else (before, after)
        return {
            "value": value,
            "wrong": wrong,
            "starts": starts,
            "record": {"containers": r.randint(1, 9)},
            "extra": [("surcharge_notice", start, {"notice_date": iso(start.date())})],
        }

    def amount(self, p, value, ctx):
        each = p["rate"] + (p["extra"] if value.date() >= ctx["starts"] else 0)
        return money(each * ctx["record"]["containers"])


FAMILIES: dict[str, Family] = {f.name: f for f in (FuelSurcharge(), ImportDuty(), EmergencySurcharge(), TruckCharging())}
CARRIERS = {
    "fuel": ["Redwing Freight", "Stonebridge Trucking", "Alder Transport"],
    "customs": ["Keystone Entry Services", "Harrow Customs Brokers", "Pinnace Trade Services"],
    "emergency": ["Harborline Shipping", "Bluepeak Ocean", "Meridian Tide Lines"],
    "electric": ["Voltyard Charging", "Dockside Power", "Amber Grid Depots"],
}
