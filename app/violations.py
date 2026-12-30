"""Девять видов нарушений."""

from datetime import datetime

from app import fuel, rules
from app.data import Fleet, group

TYPES = ["VEHICLE_OVERLAP", "DRIVER_OVERLAP", "LICENSE_CATEGORY_MISMATCH", "LICENSE_EXPIRED",
         "ODOMETER_GAP", "VEHICLE_DECOMMISSIONED", "VEHICLE_IN_MAINTENANCE",
         "MAINTENANCE_OVERDUE", "FUEL_OVERRUN"]


def violation(kind: str, w: dict, related: str | None = None, **details) -> dict:
    return {"type": kind, "occurred_at": w["departure_at"].isoformat(), "vehicle_id": w["vehicle_id"],
            "driver_id": w["driver_id"], "subject_type": "waybill", "subject_id": w["waybill_id"],
            "related_id": related, "details": details}


def time_overlaps(fleet: Fleet, field: str, kind: str):
    for sheets in group(fleet.waybills, field).values():  # уже по выезду и номеру
        for i, first in enumerate(sheets):
            for later in sheets[i + 1:]:
                if later["departure_at"] >= first["return_at"]:
                    break
                if rules.overlaps(first["departure_at"], first["return_at"],
                                  later["departure_at"], later["return_at"]):
                    yield violation(kind, later, first["waybill_id"],
                                    related_departure_at=first["departure_at"].isoformat(),
                                    related_return_at=first["return_at"].isoformat())


def licenses(fleet: Fleet):
    for w in fleet.waybills:
        vehicle, driver = fleet.vehicles[w["vehicle_id"]], fleet.drivers[w["driver_id"]]
        if vehicle["license_category"] not in driver["license_categories"]:
            yield violation("LICENSE_CATEGORY_MISMATCH", w, required=vehicle["license_category"],
                            driver_categories=driver["license_categories"])
        if w["departure_at"].date() > driver["license_valid_until"]:
            yield violation("LICENSE_EXPIRED", w,
                            license_valid_until=driver["license_valid_until"].isoformat())
        if vehicle["status"] == "decommissioned":
            yield violation("VEHICLE_DECOMMISSIONED", w)


def per_vehicle(fleet: Fleet):
    """Одометр, ремонт и просроченное ТО: идём по листам каждой машины по порядку."""
    services = group(fleet.maintenance, "vehicle_id")
    for vehicle_id, sheets in group(fleet.waybills, "vehicle_id").items():
        vehicle = fleet.vehicles[vehicle_id]
        records = services.get(vehicle_id, [])
        expected, previous, reported = vehicle["odometer_km"], None, None
        for w in sheets:
            start = w["odometer_start"]
            if rules.odometer_gap(expected, start):
                yield violation("ODOMETER_GAP", w, previous, expected=expected, actual=start,
                                delta=start - expected)
            expected, previous = w["odometer_end"], w["waybill_id"]

            for m in records:  # по возрастанию начала: берём самую раннюю
                if rules.overlaps(w["departure_at"], w["return_at"], m["started_at"], m["finished_at"]):
                    finished = m["finished_at"].isoformat() if m["finished_at"] else None
                    yield violation("VEHICLE_IN_MAINTENANCE", w, m["maintenance_id"],
                                    maintenance_type=m["type"], started_at=m["started_at"].isoformat(),
                                    finished_at=finished)
                    break

            service = last_service(vehicle, records, w["departure_at"])[0]
            since = w["odometer_end"] - service
            if since > vehicle["service_interval_km"] and service != reported:
                reported = service
                yield violation("MAINTENANCE_OVERDUE", w, service_odometer=service,
                                odometer_end=w["odometer_end"], km_since_service=since,
                                service_interval_km=vehicle["service_interval_km"])


def last_service(vehicle: dict, records: list[dict], until: datetime) -> tuple[int, datetime | None]:
    """Пробег и время последнего планового ТО, начатого не позже until."""
    done = [m for m in records if m["type"] == "scheduled" and m["started_at"] <= until]
    if done:
        return done[-1]["odometer_km"], done[-1]["started_at"]
    known = vehicle["last_service_odometer_km"]
    return (vehicle["odometer_km"] if known is None else known), None


def fuel_overruns(fleet: Fleet):
    for (vehicle_id, year, month), item in fuel.monthly(fleet).items():
        if fuel.is_overrun(item):
            yield {"type": "FUEL_OVERRUN", "occurred_at": datetime(year, month, 1).isoformat(),
                   "vehicle_id": vehicle_id, "driver_id": None, "subject_type": "vehicle_month",
                   "subject_id": vehicle_id, "related_id": None,
                   "details": {"year": year, "month": month, "mileage_km": item["mileage"],
                               "norm_liters": round(item["norm"], 2),
                               "actual_liters": round(item["actual"], 2),
                               "deviation_pct": fuel.deviation_pct(item)}}


def find(fleet: Fleet, kind: str | None = None) -> list[dict]:
    found = [*time_overlaps(fleet, "vehicle_id", "VEHICLE_OVERLAP"),
             *time_overlaps(fleet, "driver_id", "DRIVER_OVERLAP"),
             *licenses(fleet), *per_vehicle(fleet)]
    if kind in (None, "FUEL_OVERRUN"):  # только этому виду нужны нормы
        found += fuel_overruns(fleet)
    if kind:
        found = [v for v in found if v["type"] == kind]
    return sorted(found, key=lambda v: (v["occurred_at"], v["type"], v["subject_id"], v["related_id"] or ""))