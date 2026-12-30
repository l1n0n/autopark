"""Записи из базы с настоящими типами: числа, даты, списки."""

from datetime import date, datetime

from app import db

INTS = {"year", "odometer_km", "last_service_odometer_km", "service_interval_km", "odometer_start", "odometer_end"}
FLOATS = {"base_consumption_l_100km", "coefficient", "liters", "price_per_liter", "cost"}
MOMENTS = {"departure_at", "return_at", "filled_at", "started_at", "finished_at"}
DATES = {"license_valid_until", "hired_at"}


def convert(field: str, value: str):
    if value == "":
        return None
    if field in INTS:
        return int(value)
    if field in FLOATS:
        return float(value)
    if field in MOMENTS:
        return datetime.fromisoformat(value)
    if field in DATES:
        return date.fromisoformat(value)
    if field == "license_categories":
        return value.split(";")
    return value


def load(dataset: str) -> dict[str, dict]:
    return {key: {f: convert(f, v) for f, v in row.items()} for key, row in db.load(dataset).items()}


def public(row: dict) -> dict:
    """Запись для JSON: даты строками, у путевого листа добавлен пробег."""
    out = {k: v.isoformat() if isinstance(v, date) else v for k, v in row.items()}
    if "odometer_end" in row:
        out["mileage_km"] = row["odometer_end"] - row["odometer_start"]
    return out


class Fleet:
    """Всё нужное для нарушений и отчётов, загруженное один раз на запрос."""

    def __init__(self):
        self.vehicles = load("vehicles")
        self.drivers = load("drivers")
        self.norms = {(n["fuel_type"], n["season"]): n["coefficient"] for n in load("fuel_norms").values()}
        self.waybills = sorted(load("waybills").values(), key=lambda w: (w["departure_at"], w["waybill_id"]))
        self.fuel = list(load("fuel_records").values())
        self.maintenance = sorted(load("maintenance").values(), key=lambda m: (m["started_at"], m["maintenance_id"]))


def group(rows: list[dict], field: str) -> dict[str, list[dict]]:
    result: dict[str, list[dict]] = {}
    for row in rows:
        result.setdefault(row[field], []).append(row)
    return result