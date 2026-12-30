import csv
import io
import json
import re
from datetime import date

from fastapi import APIRouter, Request, Response

from app import data, reports, violations
from app.errors import ApiError

router = APIRouter()


def bad(name: str) -> ApiError:
    return ApiError(400, "INVALID_PARAMETER", f"Неверный параметр {name}")


def integer(params, name: str, low: int, high: int, default: int | None = None) -> int:
    value = params.get(name)
    if value is None and default is not None:
        return default
    if value is None or not re.fullmatch(r"[0-9]{1,9}", value) or not low <= int(value) <= high:
        raise bad(name)
    return int(value)


def day(params, name: str, required: bool = False) -> date | None:
    value = params.get(name)
    if value is None and not required:
        return None
    try:
        if value is None or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError
        return date.fromisoformat(value)
    except ValueError:
        raise bad(name)


def choice(params, name: str, allowed) -> str | None:
    value = params.get(name)
    if value is not None and value not in allowed:
        raise bad(name)
    return value


def period(params) -> tuple[date | None, date | None]:
    start, end = day(params, "from"), day(params, "to")
    if start and end and start > end:
        raise bad("to")
    return start, end


def page(params, rows: list[dict]) -> dict:
    limit = integer(params, "limit", 1, 1000, 100)
    offset = integer(params, "offset", 0, 10**9, 0)
    return {"items": [data.public(r) for r in rows[offset:offset + limit]],
            "total": len(rows), "limit": limit, "offset": offset}


def filtered(rows, params, fields) -> list[dict]:
    for field in fields:
        value = params.get(field)
        if value is not None:
            rows = [r for r in rows if r[field] == value]
    return rows


def card(dataset: str, key: str) -> dict:
    row = data.load(dataset).get(key)
    if row is None:
        raise ApiError(404, "NOT_FOUND", "Запись не найдена")
    return data.public(row)


@router.get("/vehicles")
def vehicles(request: Request):
    q = request.query_params
    choice(q, "status", {"active", "decommissioned"})
    choice(q, "type", {"truck", "car", "bus"})
    choice(q, "fuel_type", {"diesel", "petrol", "gas"})
    rows = [r for _, r in sorted(data.load("vehicles").items())]
    return page(q, filtered(rows, q, ["status", "type", "fuel_type"]))


@router.get("/drivers")
def drivers(request: Request):
    q = request.query_params
    choice(q, "status", {"active", "dismissed"})
    rows = [r for _, r in sorted(data.load("drivers").items())]
    return page(q, filtered(rows, q, ["status"]))


@router.get("/waybills")
def waybills(request: Request):
    q = request.query_params
    start, end = period(q)
    rows = filtered(list(data.load("waybills").values()), q, ["vehicle_id", "driver_id"])
    rows = [r for r in rows
            if (not start or r["departure_at"].date() >= start)
            and (not end or r["departure_at"].date() <= end)]
    return page(q, sorted(rows, key=lambda r: (r["departure_at"], r["waybill_id"])))


@router.get("/vehicles/{key}")
def vehicle(key: str):
    return card("vehicles", key)


@router.get("/drivers/{key}")
def driver(key: str):
    return card("drivers", key)


@router.get("/waybills/{key}")
def waybill(key: str):
    return card("waybills", key)


@router.get("/reports/{name}")
def report(name: str, request: Request):
    if name not in reports.COLUMNS:
        raise ApiError(404, "NOT_FOUND", "Нет такого отчёта")
    q = request.query_params
    output = choice(q, "format", {"json", "csv"}) or "json"
    if name == "violations":
        kind = choice(q, "type", violations.TYPES)
        start, end = period(q)
        rows = [v for v in violations.find(data.Fleet(), kind)
                if (not start or v["occurred_at"][:10] >= start.isoformat())
                and (not end or v["occurred_at"][:10] <= end.isoformat())]
        used = {k: q[k] for k in ("type", "from", "to") if k in q}
    elif name == "maintenance-due":
        as_of = day(q, "as_of", required=True)
        rows = reports.maintenance_due(data.Fleet(), as_of)
        used = {"as_of": as_of.isoformat()}
    else:
        year, month = integer(q, "year", 2000, 2100), integer(q, "month", 1, 12)
        build = {"fuel": reports.fuel_report, "utilization": reports.utilization,
                 "drivers": reports.drivers_report}[name]
        rows = build(data.Fleet(), year, month)
        used = {"year": year, "month": month}
    if output == "json":
        return {"report": name, "params": used, "rows": rows}
    columns = reports.COLUMNS[name].split()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns)
    for row in rows:
        writer.writerow([cell(row[c]) for c in columns])
    return Response(buffer.getvalue(), media_type="text/csv; charset=utf-8")


def cell(value):
    if value is None:
        return ""
    if isinstance(value, (dict, bool)):
        return json.dumps(value, ensure_ascii=False)
    return value