"""Расход топлива по машинам и месяцам."""

from app.data import Fleet


class NormMissing(Exception):
    pass


def monthly(fleet: Fleet, only: tuple[int, int] | None = None) -> dict:
    """{(машина, год, месяц): {"mileage", "norm", "actual"}} без округления."""
    totals: dict = {}

    def cell(vehicle_id, moment):
        key = (vehicle_id, moment.year, moment.month)
        return totals.setdefault(key, {"mileage": 0, "norm": 0.0, "actual": 0.0})

    for w in fleet.waybills:
        moment = w["departure_at"]
        if only and (moment.year, moment.month) != only:
            continue
        vehicle = fleet.vehicles[w["vehicle_id"]]
        season = "winter" if moment.month in (11, 12, 1, 2, 3) else "summer"
        coefficient = fleet.norms.get((vehicle["fuel_type"], season))
        if coefficient is None:
            raise NormMissing
        mileage = w["odometer_end"] - w["odometer_start"]
        item = cell(w["vehicle_id"], moment)
        item["mileage"] += mileage
        item["norm"] += mileage * vehicle["base_consumption_l_100km"] * coefficient / 100
    for f in fleet.fuel:
        moment = f["filled_at"]
        if not only or (moment.year, moment.month) == only:
            cell(f["vehicle_id"], moment)["actual"] += f["liters"]
    return totals


def is_overrun(item: dict) -> bool:
    # запас 1e-9 защищает границу «ровно 10 %» от погрешности дробных чисел
    return item["actual"] > item["norm"] * 1.1 + 1e-9


def deviation_pct(item: dict) -> float | None:
    if not item["norm"]:
        return None
    return round((item["actual"] - item["norm"]) / item["norm"] * 100, 1)