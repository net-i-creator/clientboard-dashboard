from datetime import datetime

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.config import CASE_ROOT, get_settings
from app.db import get_connection
from app.formatting import format_compact_money, format_money
from app.repository import (
    PRIORITIES,
    PRIORITY_LABELS,
    SOURCE_LABELS,
    SOURCES,
    STATUSES,
    STATUS_LABELS,
    complete_followup,
    create_client,
    get_client,
    list_clients,
    update_followup,
    update_priority,
    update_status,
)


router = APIRouter()
templates = Jinja2Templates(directory=CASE_ROOT / "app" / "templates")
templates.env.filters["money"] = format_money
templates.env.filters["compact_money"] = format_compact_money


def wants_json(request: Request) -> bool:
    accept = request.headers.get("accept", "")
    requested_with = request.headers.get("x-requested-with", "")
    return "application/json" in accept or requested_with == "fetch"


def validate_client_payload(data: dict) -> dict[str, str]:
    errors: dict[str, str] = {}

    for field in ("name", "contact", "service"):
        if not data.get(field, "").strip():
            errors[field] = "Заполните это поле."

    if data.get("source") not in SOURCES:
        errors["source"] = "Выберите источник из списка."
    if data.get("status") not in STATUSES:
        errors["status"] = "Выберите корректный статус."
    if data.get("priority") not in PRIORITIES:
        errors["priority"] = "Выберите корректный приоритет."

    budget = data.get("budget")
    if budget not in ("", None):
        try:
            if int(budget) < 0:
                errors["budget"] = "Бюджет не может быть отрицательным."
        except ValueError:
            errors["budget"] = "Бюджет должен быть числом."

    next_action_date = data.get("next_action_date")
    if next_action_date:
        try:
            datetime.strptime(next_action_date, "%Y-%m-%d")
        except ValueError:
            errors["next_action_date"] = "Используйте формат YYYY-MM-DD."

    return errors


def validate_followup_payload(data: dict) -> dict[str, str]:
    errors: dict[str, str] = {}

    if not data.get("next_action", "").strip():
        errors["next_action"] = "Опишите следующее действие."
    if not data.get("next_action_date", "").strip():
        errors["next_action_date"] = "Выберите дату."
    else:
        try:
            datetime.strptime(data["next_action_date"], "%Y-%m-%d")
        except ValueError:
            errors["next_action_date"] = "Используйте формат YYYY-MM-DD."
    if data.get("priority") and data["priority"] not in PRIORITIES:
        errors["priority"] = "Выберите корректный приоритет."

    return errors


def normalize_client_payload(data: dict) -> dict:
    return {
        "name": data["name"].strip(),
        "contact": data["contact"].strip(),
        "source": data["source"],
        "service": data["service"].strip(),
        "status": data["status"],
        "priority": data["priority"],
        "budget": int(data["budget"]) if data.get("budget") not in ("", None) else None,
        "next_action": data.get("next_action", "").strip() or "Разобрать заявку и назначить следующий шаг",
        "next_action_date": data.get("next_action_date") or None,
        "notes": data.get("notes", "").strip() or "Заметок пока нет.",
    }


@router.get("/clients/list")
def clients_partial(request: Request, q: str = "", status_filter: str = ""):
    priority_filter = request.query_params.get("priority_filter", "")
    source_filter = request.query_params.get("source_filter", "")
    if status_filter and status_filter not in STATUSES:
        raise HTTPException(status_code=400, detail="Некорректный фильтр статуса.")
    if priority_filter and priority_filter not in PRIORITIES:
        raise HTTPException(status_code=400, detail="Некорректный фильтр приоритета.")
    if source_filter and source_filter not in SOURCES:
        raise HTTPException(status_code=400, detail="Некорректный фильтр источника.")

    settings = get_settings()
    with get_connection(settings.database_path) as connection:
        clients = list_clients(
            connection,
            q=q,
            status=status_filter,
            priority=priority_filter,
            source=source_filter,
        )

    return templates.TemplateResponse(
        request,
        "partials/client_list.html",
        {
            "request": request,
            "clients": clients,
            "statuses": STATUSES,
            "status_labels": STATUS_LABELS,
            "priorities": PRIORITIES,
            "priority_labels": PRIORITY_LABELS,
            "sources": SOURCES,
            "source_labels": SOURCE_LABELS,
            "q": q,
            "selected_status": status_filter,
            "selected_priority": priority_filter,
            "selected_source": source_filter,
        },
    )


@router.post("/clients")
def create_client_endpoint(
    request: Request,
    name: str = Form(""),
    contact: str = Form(""),
    source: str = Form(""),
    service: str = Form(""),
    status_value: str = Form("new", alias="status"),
    priority: str = Form("medium"),
    budget: str = Form(""),
    next_action: str = Form(""),
    next_action_date: str = Form(""),
    notes: str = Form(""),
):
    payload = {
        "name": name,
        "contact": contact,
        "source": source,
        "service": service,
        "status": status_value,
        "priority": priority,
        "budget": budget,
        "next_action": next_action,
        "next_action_date": next_action_date,
        "notes": notes,
    }
    errors = validate_client_payload(payload)
    if errors:
        if wants_json(request):
            return JSONResponse({"ok": False, "errors": errors}, status_code=400)
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            {
                "request": request,
                "clients": [],
                "all_clients": [],
                "pipeline": {status: [] for status in STATUSES},
                "metrics": {"open_leads": 0, "followups_due": 0, "estimate_value": 0, "won_this_month": 0},
                "followups": [],
                "statuses": STATUSES,
                "status_labels": STATUS_LABELS,
                "priorities": PRIORITIES,
                "priority_labels": PRIORITY_LABELS,
                "sources": SOURCES,
                "source_labels": SOURCE_LABELS,
                "q": "",
                "selected_status": "",
                "form_errors": errors,
                "form_values": payload,
            },
            status_code=400,
        )

    settings = get_settings()
    with get_connection(settings.database_path) as connection:
        client = create_client(connection, normalize_client_payload(payload))

    if wants_json(request):
        return JSONResponse({"ok": True, "message": "Клиент сохранен.", "client": client}, status_code=201)

    return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/clients/{client_id}")
def client_detail(request: Request, client_id: int):
    settings = get_settings()
    with get_connection(settings.database_path) as connection:
        client = get_client(connection, client_id)

    if client is None:
        raise HTTPException(status_code=404, detail="Клиент не найден.")

    if wants_json(request):
        return {
            "ok": True,
            "client": client,
            "status_label": STATUS_LABELS[client["status"]],
            "priority_label": PRIORITY_LABELS[client["priority"]],
            "source_label": SOURCE_LABELS[client["source"]],
        }

    return templates.TemplateResponse(
        request,
        "partials/client_detail.html",
        {
            "request": request,
            "client": client,
            "statuses": STATUSES,
            "status_labels": STATUS_LABELS,
            "priorities": PRIORITIES,
            "priority_labels": PRIORITY_LABELS,
            "source_labels": SOURCE_LABELS,
        },
    )


@router.post("/clients/{client_id}/status")
def update_client_status(request: Request, client_id: int, status_value: str = Form("", alias="status")):
    if status_value not in STATUSES:
        return JSONResponse({"ok": False, "errors": {"status": "Выберите корректный статус."}}, status_code=400)

    settings = get_settings()
    with get_connection(settings.database_path) as connection:
        if get_client(connection, client_id) is None:
            raise HTTPException(status_code=404, detail="Клиент не найден.")
        client = update_status(connection, client_id, status_value)

    if wants_json(request):
        return JSONResponse({"ok": True, "message": "Статус обновлен.", "client": client})

    return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/clients/{client_id}/priority")
def update_client_priority(request: Request, client_id: int, priority: str = Form("")):
    if priority not in PRIORITIES:
        return JSONResponse({"ok": False, "errors": {"priority": "Выберите корректный приоритет."}}, status_code=400)

    settings = get_settings()
    with get_connection(settings.database_path) as connection:
        if get_client(connection, client_id) is None:
            raise HTTPException(status_code=404, detail="Клиент не найден.")
        client = update_priority(connection, client_id, priority)

    if wants_json(request):
        return JSONResponse({"ok": True, "message": "Приоритет обновлен.", "client": client})

    return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/clients/{client_id}/follow-up")
def update_client_followup(
    request: Request,
    client_id: int,
    next_action: str = Form(""),
    next_action_date: str = Form(""),
    priority: str = Form(""),
):
    payload = {
        "next_action": next_action,
        "next_action_date": next_action_date,
        "priority": priority,
    }
    errors = validate_followup_payload(payload)
    if errors:
        return JSONResponse({"ok": False, "errors": errors}, status_code=400)

    settings = get_settings()
    with get_connection(settings.database_path) as connection:
        if get_client(connection, client_id) is None:
            raise HTTPException(status_code=404, detail="Клиент не найден.")
        client = update_followup(
            connection,
            client_id,
            next_action.strip(),
            next_action_date,
            priority or None,
        )

    if wants_json(request):
        return JSONResponse({"ok": True, "message": "Дело сохранено.", "client": client})

    return RedirectResponse("/follow-ups", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/clients/{client_id}/follow-up/complete")
def complete_client_followup(request: Request, client_id: int):
    settings = get_settings()
    with get_connection(settings.database_path) as connection:
        if get_client(connection, client_id) is None:
            raise HTTPException(status_code=404, detail="Клиент не найден.")
        client = complete_followup(connection, client_id)

    if wants_json(request):
        return JSONResponse({"ok": True, "message": "Дело закрыто.", "client": client})

    return RedirectResponse("/follow-ups", status_code=status.HTTP_303_SEE_OTHER)
