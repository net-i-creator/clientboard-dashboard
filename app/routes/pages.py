from datetime import datetime

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import RedirectResponse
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
    dashboard_metrics,
    followup_groups,
    followup_urgency_segments,
    group_by_status,
    get_client,
    list_clients,
    priority_segments,
    recent_clients,
    source_segments,
    status_segments,
    upcoming_followups,
    update_followup,
    value_segments,
)


router = APIRouter()
templates = Jinja2Templates(directory=CASE_ROOT / "app" / "templates")
templates.env.filters["money"] = format_money
templates.env.filters["compact_money"] = format_compact_money


def app_context(request: Request, active_page: str, q: str = "", status: str = "", priority: str = "", source: str = "") -> dict:
    settings = get_settings()
    with get_connection(settings.database_path) as connection:
        filtered_clients = list_clients(connection, q=q, status=status, priority=priority, source=source)
        all_clients = list_clients(connection)

    pipeline = group_by_status(all_clients)
    metrics = dashboard_metrics(all_clients)
    status_totals = {status: sum(client["budget"] or 0 for client in pipeline[status]) for status in STATUSES}

    return {
        "request": request,
        "active_page": active_page,
        "clients": filtered_clients,
        "all_clients": all_clients,
        "pipeline": pipeline,
        "status_totals": status_totals,
        "metrics": metrics,
        "followups": upcoming_followups(all_clients),
        "followup_groups": followup_groups(all_clients),
        "recent_clients": recent_clients(all_clients),
        "status_chart": status_segments(all_clients),
        "source_chart": source_segments(all_clients),
        "value_chart": value_segments(all_clients),
        "priority_chart": priority_segments(all_clients),
        "urgency_chart": followup_urgency_segments(all_clients),
        "statuses": STATUSES,
        "status_labels": STATUS_LABELS,
        "priorities": PRIORITIES,
        "priority_labels": PRIORITY_LABELS,
        "sources": SOURCES,
        "source_labels": SOURCE_LABELS,
        "q": q,
        "selected_status": status,
        "selected_priority": priority,
        "selected_source": source,
    }


@router.get("/")
def home(request: Request):
    return dashboard(request)


@router.get("/dashboard")
def dashboard(request: Request):
    return templates.TemplateResponse(request, "dashboard.html", app_context(request, "dashboard"))


@router.get("/pipeline")
def pipeline(request: Request):
    return templates.TemplateResponse(request, "pipeline.html", app_context(request, "pipeline"))


@router.get("/clients")
def clients_page(request: Request, q: str = "", status_filter: str = "", priority_filter: str = "", source_filter: str = ""):
    return templates.TemplateResponse(
        request,
        "clients.html",
        app_context(
            request,
            "clients",
            q=q,
            status=status_filter,
            priority=priority_filter,
            source=source_filter,
        ),
    )


@router.get("/follow-ups")
def followups_page(request: Request):
    return templates.TemplateResponse(request, "followups.html", app_context(request, "followups"))


@router.post("/follow-ups")
def followups_fallback(
    client_id: int = Form(...),
    next_action: str = Form(""),
    next_action_date: str = Form(""),
    priority: str = Form(""),
):
    if not next_action.strip():
        raise HTTPException(status_code=400, detail="Опишите следующее действие.")
    try:
        datetime.strptime(next_action_date, "%Y-%m-%d")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Используйте формат YYYY-MM-DD.") from exc
    if priority and priority not in PRIORITIES:
        raise HTTPException(status_code=400, detail="Выберите корректный приоритет.")

    settings = get_settings()
    with get_connection(settings.database_path) as connection:
        if get_client(connection, client_id) is None:
            raise HTTPException(status_code=404, detail="Клиент не найден.")
        update_followup(connection, client_id, next_action.strip(), next_action_date, priority or None)

    return RedirectResponse("/follow-ups", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/demo")
def demo_page(request: Request):
    return templates.TemplateResponse(request, "demo.html", app_context(request, "demo"))
