import re
from datetime import date, datetime


class RowError(Exception):
    def __init__(self, field: str, code: str):
        self.field, self.code = field, code


def require(ok: bool, field: str, code: str = "INVALID_VALUE") -> None:
    if not ok:
        raise RowError(field, code)


def matches(row: dict, field: str, pattern: str) -> None:
    require(re.fullmatch(pattern, row[field]) is not None, field, "INVALID_FORMAT")


def number(row: dict, field: str, pattern: str = r"\d+(\.\d+)?") -> float:
    matches(row, field, pattern)
    return float(row[field])


def day(row: dict, field: str) -> None:
    matches(row, field, r"\d{4}-\d{2}-\d{2}")
    try:
        date.fromisoformat(row[field])
    except ValueError:
        raise RowError(field, "INVALID_FORMAT")


def moment(row: dict, field: str) -> datetime:
    matches(row, field, r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
    try:
        return datetime.fromisoformat(row[field])
    except ValueError:
        raise RowError(field, "INVALID_FORMAT")


def vehicle(row: dict) -> None:
    matches(row, "vehicle_id", r"V-\d{3}")
    require(row["type"] in {"truck", "car", "bus"}, "type")
    require(1990 <= number(row, "year", r"\d{4}") <= date.today().year, "year")
    require(row["fuel_type"] in {"diesel", "petrol", "gas"}, "fuel_type")
    require(number(row, "base_consumption_l_100km") > 0, "base_consumption_l_100km")
    odometer = number(row, "odometer_km", r"\d+")
    require(number(row, "service_interval_km", r"\d+") > 0, "service_interval_km")
    require(row["license_category"] in {"B", "C", "D"}, "license_category")
    require(row["status"] in {"active", "decommissioned"}, "status")
    if row["last_service_odometer_km"]:
        last = number(row, "last_service_odometer_km", r"\d+")
        require(last <= odometer, "last_service_odometer_km", "CROSS_FIELD_VIOLATION")


def driver(row: dict) -> None:
    matches(row, "driver_id", r"D-\d{3}")
    matches(row, "license_number", r"\d{2} \d{2} \d{6}")
    require(set(row["license_categories"].split(";")) <= {"B", "C", "D"}, "license_categories")
    day(row, "license_valid_until")
    day(row, "hired_at")
    require(row["status"] in {"active", "dismissed"}, "status")


def fuel_norm(row: dict) -> None:
    require(row["fuel_type"] in {"diesel", "petrol", "gas"}, "fuel_type")
    require(row["season"] in {"summer", "winter"}, "season")
    require(0.5 <= number(row, "coefficient") <= 2.0, "coefficient")


def waybill(row: dict) -> None:
    matches(row, "waybill_id", r"WB-\d{6}")
    departure = moment(row, "departure_at")
    back = moment(row, "return_at")
    start = number(row, "odometer_start", r"\d+")
    end = number(row, "odometer_end", r"\d+")
    require(back > departure, "return_at", "CROSS_FIELD_VIOLATION")
    require(end >= start, "odometer_end", "CROSS_FIELD_VIOLATION")
    require(end - start <= 5000, "odometer_end")


def fuel_record(row: dict) -> None:
    matches(row, "record_id", r"F-\d{6}")
    moment(row, "filled_at")
    require(number(row, "liters") > 0, "liters")
    require(number(row, "price_per_liter") > 0, "price_per_liter")


def maintenance(row: dict) -> None:
    matches(row, "maintenance_id", r"M-\d{5}")
    require(row["type"] in {"scheduled", "repair"}, "type")
    started = moment(row, "started_at")
    number(row, "odometer_km", r"\d+")
    number(row, "cost")
    if row["finished_at"]:
        require(moment(row, "finished_at") >= started, "finished_at", "CROSS_FIELD_VIOLATION")