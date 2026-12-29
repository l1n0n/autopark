"""Стартовый сервис: FastAPI и PostgreSQL.

Платформа запускает его так же, как вы локально: `uvicorn app.main:app` на порту 8000, адрес
базы — в переменной DATABASE_URL. Отсюда начинается решение кейса: добавляйте свои модули в
папку app/ и эндпоинты по контракту API из задания.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from app import db, imports


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.migrate()  # схема создаётся при старте и переживает перезапуск сервиса
    yield


app = FastAPI(title="Сервис кейса", lifespan=lifespan)


def error(code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=400)


@app.get("/health")
def health() -> dict:
    """Платформа ждёт, пока сервис ответит здесь, и только потом начинает проверку."""
    datasets = ["vehicles", "drivers", "fuel_norms",
                "waybills", "fuel_records", "maintenance"]
    saved = db.counts()
    return {
        "status": "ok",
        "db": db.ping(),
        "records": {name: saved.get(name, 0) for name in datasets},
    }


FILE_FORM = {"requestBody": {"content": {"multipart/form-data": {"schema": {
    "type": "object", "properties": {"file": {"type": "string", "format": "binary"}},
}}}}}


@app.post("/import/{dataset}", openapi_extra=FILE_FORM)
async def import_dataset(dataset: str, request: Request):
    if dataset not in imports.DATASETS:
        return error("UNKNOWN_DATASET", "Неизвестный набор данных")
    async with request.form() as form:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            return error("FILE_REQUIRED", "Передайте файл в поле file")
        raw = await file.read()
    try:
        return await run_in_threadpool(imports.import_file, dataset, raw)
    except imports.FileError as e:
        return error(e.code, e.message)