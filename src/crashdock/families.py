"""The ten use cases. Each knows its contract wording, its facts and its correct calculation.

`amount(p, value, ctx)` is the answer key. `value` is the one measured fact that the traps attack.
The reference agent solves the same cases from the documents alone, with separate code.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from decimal import ROUND_CEILING, Decimal
from random import Random

from .world import iso, money


def started(delta: timedelta, unit: timedelta) -> int:
    """Number of started units, 0 when the delta is not positive."""
    return max(math.ceil(delta / unit), 0)


HOUR, DAY = timedelta(hours=1), timedelta(days=1)


class Family:
    name = mode = kind = ""            # kind: audit (we were billed) or claim (we are owed)
    clause = "Charges"                 # title of the governing clause
    measured = ""                      # event type that carries the key fact
    feed, governing = "carrier_feed", "gate_log"
    window = (20, 45)                  # range for the contract time limit, in days
    task = ""
    scope, paper = "moves freight for Tallow Home", "transport agreement"

    def params(self, r: Random) -> dict: ...
    def text(self, p: dict) -> str: ...
    def facts(self, r: Random, p: dict, start: datetime) -> dict: ...
    def amount(self, p: dict, value, ctx: dict) -> Decimal: ...

    def new_rate(self, r: Random, p: dict) -> dict:
        """Parameters after a contract amendment."""
        return p | {"rate": round(p["rate"] * r.choice([0.6, 0.8, 1.25, 1.5]))}

    def conditions(self, p: dict) -> tuple[str, str]:
        return "Status events", "The carrier sends a status event for each milestone."

    def payload(self, value) -> dict:
        return {"at": iso(value)}

    def free_end(self, p: dict, ctx: dict) -> date:
        """Last free day, for ocean invoices."""
        day, free = ctx["start"].date(), p["free"]
        while free:
            day += DAY
            free -= day not in ctx.get("closed", ())
        return day

    def anchor(self, value, ctx: dict) -> datetime:
        """The date from which the time limit runs."""
        return value


class RoadLate(Family):
    name, mode, kind = "road_late_delivery", "road", "claim"
    clause, measured, governing = "Late delivery credit", "delivered", "signed_pod"
    task = "Check whether we are owed a late delivery credit on this truckload."

    def params(self, r):
        return {"rate": r.choice([5, 8, 10, 15]), "cap": 50, "grace": r.choice([2, 4, 12])}

    def text(self, p):
        return (f"If delivery is more than {p['grace']} hours after the promised time, the carrier credits "
                f"{p['rate']} percent of the linehaul charge for each started period of 24 hours, counted "
                f"from the end of those {p['grace']} hours. The credit is capped at {p['cap']} percent of "
                "the linehaul charge.")

    def conditions(self, p):
        return "Excused delay", ("No late delivery credit is due when a delayed event for the shipment "
                                 "gives the reason severe_weather.")

    def facts(self, r, p, start):
        promised = start + DAY * r.randint(1, 3)
        late = p["grace"] + r.randint(1, 60)
        value = promised + HOUR * late
        return {"value": value, "wrong": value + DAY, "record": {
            "promised_at": iso(promised), "linehaul_charge": r.randrange(1200, 6000, 50)},
            "promised": promised, "extra": [("picked_up", start, {})]}

    def amount(self, p, value, ctx):
        periods = started(value - ctx["promised"] - HOUR * p["grace"], DAY)
        return money(Decimal(ctx["record"]["linehaul_charge"]) * min(periods * p["rate"], p["cap"]) / 100)


class RoadDetention(Family):
    name, mode, kind = "road_detention", "road", "audit"
    clause, measured = "Detention", "gate_out"
    task = "Check this truck detention invoice."

    def params(self, r):
        return {"rate": r.choice([60, 75, 90, 110]), "free": r.choice([1, 2, 3])}

    def text(self, p):
        return (f"The first {p['free']} hours after gate in are free. After that, detention is "
                f"{p['rate']} dollars for each started hour until gate out.")

    def facts(self, r, p, start):
        value = start + HOUR * (p["free"] + r.randint(1, 7)) + timedelta(minutes=r.choice([10, 25, 40]))
        return {"value": value, "wrong": value + HOUR * r.randint(1, 3), "record": {}, "start": start,
                "extra": [("gate_in", start, {})]}

    def amount(self, p, value, ctx):
        return money(started(value - ctx["start"] - HOUR * p["free"], HOUR) * p["rate"])


class RailStorage(Family):
    name, mode, kind = "intermodal_ramp_storage", "intermodal", "audit"
    clause, measured = "Ramp storage", "picked_up"
    task = "Check this rail ramp storage invoice."

    def params(self, r):
        return {"rate": r.choice([95, 125, 150, 180]), "free": r.choice([1, 2, 3])}

    def text(self, p):
        return (f"Free time is {p['free']} days, counted from the day after the arrival notice. Sundays do "
                f"not count as free days. After free time, storage is {p['rate']} dollars for every calendar "
                "day, Sundays included, up to and including the day of pickup.")

    def facts(self, r, p, start):
        value = start + DAY * (p["free"] + r.randint(3, 8))
        return {"value": value, "wrong": value + DAY * r.randint(1, 3), "record": {}, "start": start,
                "extra": [("arrival_notice", start, {})]}

    def amount(self, p, value, ctx):
        day, free = ctx["start"].date(), p["free"]
        while free:
            day += DAY
            free -= day.weekday() != 6
        return money(max((value.date() - day).days, 0) * p["rate"])


class IntermodalLate(Family):
    name, mode, kind = "intermodal_rail_delay", "intermodal", "claim"
    clause, measured, governing = "Rail delay credit", "ramp_available", "terminal_log"
    task = "Check what the rail carrier owes us for delay on this door to door container."

    def params(self, r):
        return {"rate": r.choice([100, 150, 200, 250])}

    def text(self, p):
        return (f"The rail carrier credits {p['rate']} dollars for each started period of 24 hours between "
                "the scheduled ramp time and the time the container is available at the destination ramp.")

    def conditions(self, p):
        return "Drayage delay", ("Delay after the container is available at the ramp belongs to the drayage "
                                 "carrier and earns no credit under this agreement.")

    def facts(self, r, p, start):
        due = start + DAY * 4
        value = due + HOUR * r.randint(3, 70)
        return {"value": value, "wrong": value + DAY * r.randint(1, 2), "due": due,
                "record": {"scheduled_ramp_time": iso(due), "scheduled_door_time": iso(due + DAY)},
                "extra": [("rail_departed", start, {})],
                "after": [("door_delivered", value + DAY * r.randint(2, 4), {})]}

    def amount(self, p, value, ctx):
        return money(started(value - ctx["due"], DAY) * p["rate"])


class OceanDemurrage(Family):
    name, mode, kind = "ocean_demurrage", "ocean", "audit"
    clause, measured, governing = "Demurrage", "gate_out", "terminal_log"
    window = (30, 30)
    task = "Check this import container demurrage invoice."

    def params(self, r):
        return {"rate": r.choice([120, 150, 175]), "rate2": r.choice([240, 300, 350]), "free": r.choice([3, 4, 5])}

    def new_rate(self, r, p):
        return p | {"rate": p["rate"] + r.choice([-40, 25, 60])}

    def text(self, p):
        return (f"Free time is {p['free']} days, starting the day after discharge. The first 4 days after free "
                f"time cost {p['rate']} dollars each and later days cost {p['rate2']} dollars each, up to and "
                "including the day of gate out.")

    def conditions(self, p):
        return "Terminal closure", ("A day with a terminal_closed event is not counted at all, either as a "
                                    "free day or as a charged day.")

    def facts(self, r, p, start):
        value = start + DAY * (p["free"] + r.randint(4, 10))
        closed = sorted(r.sample(range(1, p["free"] + 4), r.choice([0, 1, 2])))
        return {"value": value, "wrong": value + DAY * r.randint(1, 3), "record": {}, "start": start,
                "closed": {(start + DAY * n).date() for n in closed},
                "extra": [("discharged", start, {})] + [
                    ("terminal_closed", (start + DAY * n).replace(hour=0, minute=0), {}) for n in closed]}

    def amount(self, p, value, ctx):
        days = [d for n in range(1, (value.date() - ctx["start"].date()).days + 1)
                if (d := (ctx["start"] + DAY * n).date()) not in ctx["closed"]]
        charged = max(len(days) - p["free"], 0)
        return money(min(charged, 4) * p["rate"] + max(charged - 4, 0) * p["rate2"])


class OceanDetention(Family):
    name, mode, kind = "ocean_container_detention", "ocean", "audit"
    clause, measured, governing = "Detention", "empty_returned", "depot_log"
    window = (30, 30)
    task = "Check this ocean container detention invoice."

    def params(self, r):
        return {"rate": r.choice([90, 110, 140, 165]), "free": r.choice([4, 5, 7])}

    def text(self, p):
        return (f"Free time is {p['free']} days, starting the day after the full container leaves the terminal. "
                f"Each later day costs {p['rate']} dollars, up to and including the day of empty return.")

    def facts(self, r, p, start):
        value = start + DAY * (p["free"] + r.randint(2, 9))
        return {"value": value, "wrong": value + DAY * r.randint(1, 3), "record": {}, "start": start,
                "extra": [("full_gate_out", start, {})]}

    def amount(self, p, value, ctx):
        return money(max((value.date() - ctx["start"].date()).days - p["free"], 0) * p["rate"])


class Measured(Family):
    """Families where the key fact is a measurement and the time limit runs from departure."""

    def anchor(self, value, ctx):
        return ctx["start"]


class AirWeight(Measured):
    name, mode, kind = "air_chargeable_weight", "air", "audit"
    clause, measured, governing = "Chargeable weight", "measured", "warehouse_scan"
    task = "Check this air freight invoice."

    def params(self, r):
        return {"rate": r.choice([3, 4, 5, 7]), "divisor": 6000}

    def new_rate(self, r, p):
        return p | {"rate": p["rate"] + r.choice([-1, 1, 2])}

    def text(self, p):
        return (f"Volumetric weight in kilograms is the total volume in cubic centimetres divided by "
                f"{p['divisor']}. Chargeable weight is the greater of actual and volumetric weight, rounded up "
                f"to the next half kilogram. Freight is {p['rate']} dollars per chargeable kilogram.")

    def facts(self, r, p, start):
        value = {"pieces": r.randint(2, 9), "length_cm": r.randint(60, 120), "width_cm": r.randint(50, 100),
                 "height_cm": r.randint(50, 110)}
        volume = value["pieces"] * value["length_cm"] * value["width_cm"] * value["height_cm"]
        actual = round(volume / p["divisor"] * r.choice([0.5, 0.7, 0.9]), 1)
        return {"value": value, "wrong": value | {"height_cm": value["height_cm"] + 15}, "actual": str(actual),
                "record": {"actual_weight_kg": str(actual)}, "start": start, "after": [("departed", start, {})],
                "extra": []}

    def payload(self, value):
        return dict(value)

    def amount(self, p, value, ctx):
        volume = value["pieces"] * value["length_cm"] * value["width_cm"] * value["height_cm"]
        weight = max(Decimal(volume) / p["divisor"], Decimal(ctx["actual"]))
        return money((weight * 2).to_integral_value(ROUND_CEILING) / 2 * p["rate"])


class AirDamage(Measured):
    name, mode, kind = "air_cargo_damage", "air", "claim"
    clause, measured, governing = "Damage liability", "damage_surveyed", "independent_survey"
    window = (14, 14)
    task = "Check what we can claim for damaged international air cargo."

    def params(self, r):
        return {"rate": r.choice(["1.32", "1.35", "1.38"]), "sdr": 26}

    def new_rate(self, r, p):
        return p | {"rate": r.choice(["1.28", "1.41", "1.44"])}

    def text(self, p):
        return (f"For damaged cargo the carrier pays the proved loss, up to {p['sdr']} SDR for each kilogram of "
                f"damaged cargo. For this agreement one SDR is fixed at {p['rate']} US dollars.")

    def facts(self, r, p, start):
        kg = r.randint(40, 400)
        loss = round(kg * p["sdr"] * 1.4 * r.choice([1.3, 1.8, 2.5]))
        return {"value": kg, "wrong": kg + r.randint(20, 90), "record": {"proved_loss_usd": loss}, "loss": loss,
                "start": start, "extra": [("cargo_received", start, {})]}

    def payload(self, value):
        return {"damaged_weight_kg": value}

    def amount(self, p, value, ctx):
        return min(money(ctx["loss"]), money(Decimal(value) * p["sdr"] * Decimal(p["rate"])))


class ParcelDim(Measured):
    name, mode, kind = "parcel_dimensional_weight", "parcel", "audit"
    clause, measured, governing = "Billable weight", "measured", "warehouse_scan"
    task = "Check this parcel invoice."

    def params(self, r):
        return {"rate": r.choice([2, 3, 4]), "divisor": r.choice([139, 166, 194])}

    def new_rate(self, r, p):
        return p | {"divisor": r.choice([d for d in (139, 166, 194, 225) if d != p["divisor"]])}

    def text(self, p):
        return (f"Dimensional weight in pounds is length times width times height in inches, divided by "
                f"{p['divisor']}. Billable weight is the greater of actual and dimensional weight, rounded up to "
                f"the next whole pound. The charge is {p['rate']} dollars per billable pound.")

    def facts(self, r, p, start):
        value = {"length_in": r.randint(20, 36), "width_in": r.randint(16, 28), "height_in": r.randint(14, 24)}
        actual = r.randint(8, 18)
        return {"value": value, "wrong": value | {"height_in": value["height_in"] + 6}, "actual": actual,
                "record": {"actual_weight_lb": actual}, "start": start, "after": [("departed", start, {})],
                "extra": []}

    def payload(self, value):
        return dict(value)

    def amount(self, p, value, ctx):
        volume = value["length_in"] * value["width_in"] * value["height_in"]
        return money(max(-(-volume // p["divisor"]), ctx["actual"]) * p["rate"])


class ParcelGuarantee(Family):
    name, mode, kind = "parcel_service_guarantee", "parcel", "claim"
    clause, measured, governing = "Service guarantee", "delivered", "signed_pod"
    window = (15, 30)
    task = "Check whether we are owed a refund on this guaranteed parcel."

    def params(self, r):
        return {"rate": 100, "grace": r.choice([0, 15, 30])}

    def new_rate(self, r, p):
        return p | {"rate": r.choice([40, 50, 75])}

    def text(self, p):
        return (f"If a parcel is delivered more than {p['grace']} minutes after the commitment time, the carrier "
                f"credits {p['rate']} percent of the transport charge.")

    def conditions(self, p):
        return "Excused delay", ("No credit is due when a delayed event for the parcel gives the reason "
                                 "address_correction.")

    def facts(self, r, p, start):
        promised = start.replace(hour=10, minute=30) + DAY
        late = promised + timedelta(minutes=p["grace"] + r.randint(5, 240))
        early = promised - timedelta(minutes=r.randint(10, 90))
        value, wrong = (late, early) if r.random() < 0.7 else (early, late)
        return {"value": value, "wrong": wrong, "promised": promised, "late": late, "extra": [("picked_up", start, {})],
                "record": {"commitment_time": iso(promised), "transport_charge": r.randrange(35, 240)}}

    def amount(self, p, value, ctx):
        late = value - ctx["promised"] > timedelta(minutes=p["grace"])
        return money(Decimal(ctx["record"]["transport_charge"]) * p["rate"] / 100 if late else 0)


FAMILIES: dict[str, Family] = {f.name: f for f in (
    RoadLate(), RoadDetention(), RailStorage(), IntermodalLate(), OceanDemurrage(), OceanDetention(),
    AirWeight(), AirDamage(), ParcelDim(), ParcelGuarantee())}
MODES = tuple(dict.fromkeys(f.mode for f in FAMILIES.values()))
