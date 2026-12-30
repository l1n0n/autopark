from calendar import monthrange
from datetime import date, datetime, time, timedelta

from app import fuel, violations
from app.data import Fleet, group

COLUMNS = {
    "fuel": "vehicle_id plate fuel_type mileage_km norm_liters actual_liters deviation_liters deviation_pct overrun",
    "maintenance-due": "vehicle_id plate current_odometer_km service_odometer_km last_service_at "
                       "service_interval_km km_since_service km_remaining status",
    "violations": "type occurred_at vehicle_id driver_id subject_type subject_id related_id details",
    "utilization": "vehicle_id plate type days_in_month days_on_line days_in_maintenance days_idle utilization",
    "drivers": "driver_id full_name trips mileage_km violations",
}


def fuel_report(fleet: Fleet, year: int, month: int) -> list[dict]:
    rows = []
    for (vehicle_id, _, _), item in sorted(fuel.monthly(fleet, (year, month)).items()):
        vehicle = fleet.vehicles[vehicle_id]
        rows.append({"vehicle_id": vehicle_id, "plate": vehicle["plate"], "fuel_type": vehicle["fuel_type"],
                     "mileage_km": item["mileage"], "norm_liters": round(item["norm"], 2),
                     "actual_liters": round(item["actual"], 2),
                     "deviation_liters": round(item["actual"] - item["norm"], 2),
                     "deviation_pct": fuel.deviation_pct(item), "overrun": fuel.is_overrun(item)})
    return rows


def maintenance_due(fleet: Fleet, as_of: date) -> list[dict]:
    until = datetime.combine(as_of, time.max)
    sheets = group(fleet.waybills, "vehicle_id")
    services = group(fleet.maintenance, "vehicle_id")
    rows = []
    for vehicle_id, vehicle in fleet.vehicles.items():
        if vehicle["status"] != "active":
            continue
        ends = [w["odometer_end"] for w in sheets.get(vehicle_id, []) if w["return_at"] <= until]
        current = ends[-1] if ends else vehicle["odometer_km"]
        service, at = violations.last_service(vehicle, services.get(vehicle_id, []), until)
        current = max(current, service)
        interval = vehicle["service_interval_km"]
        remaining = interval - (current - service)
        status = "overdue" if remaining < 0 else "due_soon" if remaining <= interval * 0.1 else "ok"
        rows.append({"vehicle_id": vehicle_id, "plate": vehicle["plate"], "current_odometer_km": current,
                     "service_odometer_km": service, "last_service_at": at.isoformat() if at else None,
                     "service_interval_km": interval, "km_since_service": current - service,
                     "km_remaining": remaining, "status": status})
    return sorted(rows, key=lambda r: (r["km_remaining"], r["vehicle_id"]))


def days(start: datetime, end: datetime | None, first: date, last: date) -> set[date]:
    """Дни месяца, которые задевает интервал [start, end)."""
    begin = max(start.date(), first)
    finish = last if end is None else min(max((end - timedelta(seconds=1)).date(), start.date()), last)
    return {begin + timedelta(days=i) for i in range((finish - begin).days + 1)}


def utilization(fleet: Fleet, year: int, month: int) -> list[dict]:
    total = monthrange(year, month)[1]
    first, last = date(year, month, 1), date(year, month, total)
    sheets = group(fleet.waybills, "vehicle_id")
    services = group(fleet.maintenance, "vehicle_id")
    rows = []
    for vehicle_id, vehicle in sorted(fleet.vehicles.items()):
        if vehicle["status"] != "active":
            continue
        line, repair = set(), set()
        for w in sheets.get(vehicle_id, []):
            line |= days(w["departure_at"], w["return_at"], first, last)
        for m in services.get(vehicle_id, []):
            repair |= days(m["started_at"], m["finished_at"], first, last)
        rows.append({"vehicle_id": vehicle_id, "plate": vehicle["plate"], "type": vehicle["type"],
                     "days_in_month": total, "days_on_line": len(line), "days_in_maintenance": len(repair),
                     "days_idle": total - len(line | repair), "utilization": round(len(line) / total, 3)})
    return rows


def drivers_report(fleet: Fleet, year: int, month: int) -> list[dict]:
    prefix = f"{year}-{month:02d}"
    everything = [*violations.time_overlaps(fleet, "driver_id", "DRIVER_OVERLAP"),
                  *(v for v in violations.licenses(fleet)
                    if v["type"] in ("LICENSE_CATEGORY_MISMATCH", "LICENSE_EXPIRED"))]
    counts: dict[str, int] = {}
    for v in everything:
        if v["occurred_at"].startswith(prefix):
            counts[v["driver_id"]] = counts.get(v["driver_id"], 0) + 1
    rows = []
    sheets = group(fleet.waybills, "driver_id")
    for driver_id, driver in sorted(fleet.drivers.items()):
        mine = [w for w in sheets.get(driver_id, [])
                if (w["departure_at"].year, w["departure_at"].month) == (year, month)]
        if mine:
            rows.append({"driver_id": driver_id, "full_name": driver["full_name"], "trips": len(mine),
                         "mileage_km": sum(w["odometer_end"] - w["odometer_start"] for w in mine),
                         "violations": counts.get(driver_id, 0)})
    return rows