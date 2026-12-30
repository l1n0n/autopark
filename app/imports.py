import csv
import io

from app import db, validation

DATASETS = {
    "vehicles": (
        "vehicle_id plate brand model type year fuel_type base_consumption_l_100km odometer_km "
        "last_service_odometer_km service_interval_km license_category status",
        ["vehicle_id"], ["plate"], {"last_service_odometer_km"}, validation.vehicle),
    "drivers": (
        "driver_id full_name license_number license_categories license_valid_until hired_at status",
        ["driver_id"], ["license_number"], set(), validation.driver),
    "fuel_norms": (
        "fuel_type season coefficient",
        ["fuel_type", "season"], [], set(), validation.fuel_norm),
    "waybills": (
        "waybill_id vehicle_id driver_id departure_at return_at odometer_start odometer_end "
        "route_description",
        ["waybill_id"], [], {"route_description"}, validation.waybill),
    "fuel_records": (
        "record_id vehicle_id driver_id filled_at liters price_per_liter station",
        ["record_id"], [], {"driver_id", "station"}, validation.fuel_record),
    "maintenance": (
        "maintenance_id vehicle_id type started_at finished_at odometer_km cost description",
        ["maintenance_id"], [], {"finished_at", "description"}, validation.maintenance),
}


REFERENCES = {"vehicle_id": "vehicles", "driver_id": "drivers"}


class FileError(Exception):
    def __init__(self, code: str, message: str):
        self.code, self.message = code, message


def read_csv(raw: bytes, columns: list[str]):
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise FileError("INVALID_ENCODING", "Файл не в UTF-8")
    if not text.strip():
        raise FileError("EMPTY_FILE", "Файл пустой")
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = next(reader)
        if not set(columns) <= set(header):
            raise FileError("MISSING_COLUMNS", "Не хватает колонок")
        rows = list(reader)
    except csv.Error:
        raise FileError("EMPTY_FILE", "Файл не читается как CSV")
    return header, rows


def import_file(dataset: str, raw: bytes) -> dict:
    spec, key_fields, unique_fields, optional, check = DATASETS[dataset]
    columns = spec.split()
    header, rows = read_csv(raw, columns)

    known = db.load(dataset)
    taken = {f: {record[f] for record in known.values()} for f in unique_fields}
    refs = {f: db.load(target) for f, target in REFERENCES.items()
            if f in columns and target != dataset}
    new, errors, skipped, total = {}, [], 0, 0

    for line, values in enumerate(rows, start=2):
        if not values:
            continue
        total += 1
        if len(values) != len(header) or any("\x00" in v for v in values):
            errors.append({"row": line, "field": None, "code": "PARSE_ERROR"})
            continue
        source = dict(zip(header, (v.strip() for v in values)))
        row = {c: source[c] for c in columns}
        key = "|".join(row[f] for f in key_fields)
        if known.get(key) == row:
            skipped += 1
            continue
        try:
            for field in columns:
                validation.require(bool(row[field]) or field in optional, field, "REQUIRED_FIELD_MISSING")
            check(row)
            validation.require(key not in known, key_fields[0], "UNIQUE_VIOLATION")
            for field in unique_fields:
                validation.require(row[field] not in taken[field], field, "UNIQUE_VIOLATION")
            for field, existing in refs.items():
                if row[field]:
                    validation.require(row[field] in existing, field, "REFERENCE_NOT_FOUND")
        except validation.RowError as e:
            errors.append({"row": line, "field": e.field, "code": e.code})
            continue
        known[key] = new[key] = row
        for field in unique_fields:
            taken[field].add(row[field])

    db.save(dataset, new)
    return {"total": total, "accepted": len(new), "rejected": len(errors),
            "skipped": skipped, "errors": errors}