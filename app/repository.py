from __future__ import annotations

from datetime import date
from sqlite3 import Connection


STATUSES = ("new", "contacted", "estimate_sent", "scheduled", "won", "lost")
PRIORITIES = ("low", "medium", "high")
SOURCES = ("website", "Telegram", "Avito", "referral", "manual", "repeat client")

STATUS_LABELS = {
    "new": "Новая",
    "contacted": "На связи",
    "estimate_sent": "Смета отправлена",
    "scheduled": "Запланировано",
    "won": "Успешно",
    "lost": "Потеряно",
}

PRIORITY_LABELS = {
    "low": "Низкий",
    "medium": "Средний",
    "high": "Высокий",
}

SOURCE_LABELS = {
    "website": "Сайт",
    "Telegram": "Telegram",
    "Avito": "Авито",
    "referral": "Рекомендация",
    "manual": "Вручную",
    "repeat client": "Повторный клиент",
}


def row_to_dict(row) -> dict:
    return dict(row) if row is not None else {}


def list_clients(
    connection: Connection,
    q: str = "",
    status: str = "",
    priority: str = "",
    source: str = "",
) -> list[dict]:
    query = "SELECT * FROM clients"
    clauses = []
    params: dict[str, str] = {}

    if q:
        clauses.append(
            """
            (
                name LIKE :q_raw OR contact LIKE :q_raw OR service LIKE :q_raw OR notes LIKE :q_raw
                OR LOWER(name) LIKE :q_lower OR LOWER(contact) LIKE :q_lower
                OR LOWER(service) LIKE :q_lower OR LOWER(notes) LIKE :q_lower
            )
            """
        )
        params["q_raw"] = f"%{q}%"
        params["q_lower"] = f"%{q.lower()}%"
    if status:
        clauses.append("status = :status")
        params["status"] = status
    if priority:
        clauses.append("priority = :priority")
        params["priority"] = priority
    if source:
        clauses.append("source = :source")
        params["source"] = source

    if clauses:
        query += " WHERE " + " AND ".join(clauses)

    query += """
        ORDER BY
            CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
            COALESCE(next_action_date, '9999-12-31') ASC,
            updated_at DESC
    """

    return [row_to_dict(row) for row in connection.execute(query, params).fetchall()]


def get_client(connection: Connection, client_id: int) -> dict | None:
    row = connection.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
    return row_to_dict(row) if row else None


def create_client(connection: Connection, data: dict) -> dict:
    cursor = connection.execute(
        """
        INSERT INTO clients (
            name, contact, source, service, status, priority, budget,
            next_action, next_action_date, notes
        )
        VALUES (
            :name, :contact, :source, :service, :status, :priority, :budget,
            :next_action, :next_action_date, :notes
        )
        """,
        data,
    )
    return get_client(connection, cursor.lastrowid)


def update_status(connection: Connection, client_id: int, status: str) -> dict | None:
    connection.execute(
        "UPDATE clients SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (status, client_id),
    )
    return get_client(connection, client_id)


def update_priority(connection: Connection, client_id: int, priority: str) -> dict | None:
    connection.execute(
        "UPDATE clients SET priority = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (priority, client_id),
    )
    return get_client(connection, client_id)


def update_followup(
    connection: Connection,
    client_id: int,
    next_action: str,
    next_action_date: str,
    priority: str | None = None,
) -> dict | None:
    if priority:
        connection.execute(
            """
            UPDATE clients
            SET next_action = ?, next_action_date = ?, priority = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (next_action, next_action_date, priority, client_id),
        )
    else:
        connection.execute(
            """
            UPDATE clients
            SET next_action = ?, next_action_date = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (next_action, next_action_date, client_id),
        )
    return get_client(connection, client_id)


def complete_followup(connection: Connection, client_id: int) -> dict | None:
    connection.execute(
        """
        UPDATE clients
        SET next_action = 'Дело завершено. Назначьте следующий шаг.',
            next_action_date = NULL,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (client_id,),
    )
    return get_client(connection, client_id)


def dashboard_metrics(clients: list[dict]) -> dict:
    today = date.today().isoformat()
    open_leads = [client for client in clients if client["status"] not in ("won", "lost")]
    due = [
        client
        for client in open_leads
        if client.get("next_action_date") and client["next_action_date"] <= today
    ]
    estimate_value = sum(client["budget"] or 0 for client in open_leads)
    won_value = sum(client["budget"] or 0 for client in clients if client["status"] == "won")

    return {
        "open_leads": len(open_leads),
        "followups_due": len(due),
        "estimate_value": estimate_value,
        "won_this_month": won_value,
        "total_clients": len(clients),
        "lost_count": len([client for client in clients if client["status"] == "lost"]),
        "high_priority": len([client for client in open_leads if client["priority"] == "high"]),
    }


def group_by_status(clients: list[dict]) -> dict[str, list[dict]]:
    return {status: [client for client in clients if client["status"] == status] for status in STATUSES}


def chart_segments(items: list[dict], keys: tuple[str, ...], field: str) -> list[dict]:
    total = max(len(items), 1)
    segments = []
    for key in keys:
        matching = [item for item in items if item[field] == key]
        segments.append(
            {
                "key": key,
                "count": len(matching),
                "value": sum(item["budget"] or 0 for item in matching),
                "percent": round((len(matching) / total) * 100),
            }
        )
    return segments


def value_segments(clients: list[dict]) -> list[dict]:
    open_value = sum(client["budget"] or 0 for client in clients if client["status"] not in ("won", "lost"))
    won_value = sum(client["budget"] or 0 for client in clients if client["status"] == "won")
    lost_value = sum(client["budget"] or 0 for client in clients if client["status"] == "lost")
    total = max(open_value + won_value + lost_value, 1)
    return [
        {"key": "open", "label": "В работе", "value": open_value, "percent": round((open_value / total) * 100)},
        {"key": "won", "label": "Выиграно", "value": won_value, "percent": round((won_value / total) * 100)},
        {"key": "lost", "label": "Потеряно", "value": lost_value, "percent": round((lost_value / total) * 100)},
    ]


def priority_segments(clients: list[dict]) -> list[dict]:
    active = [client for client in clients if client["status"] not in ("won", "lost")]
    return chart_segments(active, PRIORITIES, "priority")


def followup_urgency_segments(clients: list[dict]) -> list[dict]:
    today = date.today().isoformat()
    active = [
        client
        for client in clients
        if client["status"] not in ("won", "lost") and client.get("next_action_date")
    ]
    total = max(len(active), 1)
    overdue = len([client for client in active if client["next_action_date"] < today])
    today_count = len([client for client in active if client["next_action_date"] == today])
    upcoming = len([client for client in active if client["next_action_date"] > today])
    return [
        {"key": "overdue", "label": "Просрочено", "count": overdue, "percent": round((overdue / total) * 100)},
        {"key": "today", "label": "Сегодня", "count": today_count, "percent": round((today_count / total) * 100)},
        {"key": "upcoming", "label": "Дальше", "count": upcoming, "percent": round((upcoming / total) * 100)},
    ]


def source_segments(clients: list[dict]) -> list[dict]:
    return chart_segments(clients, SOURCES, "source")


def status_segments(clients: list[dict]) -> list[dict]:
    return chart_segments(clients, STATUSES, "status")


def upcoming_followups(clients: list[dict]) -> list[dict]:
    followups = [
        client
        for client in clients
        if client["status"] not in ("won", "lost") and client.get("next_action_date")
    ]
    return sorted(followups, key=lambda client: (client["next_action_date"], client["name"]))[:6]


def followup_groups(clients: list[dict]) -> dict[str, list[dict]]:
    today = date.today().isoformat()
    active = [
        client
        for client in clients
        if client["status"] not in ("won", "lost") and client.get("next_action_date")
    ]
    groups = {"overdue": [], "today": [], "upcoming": []}
    for client in sorted(active, key=lambda item: (item["next_action_date"], item["name"])):
        if client["next_action_date"] < today:
            groups["overdue"].append(client)
        elif client["next_action_date"] == today:
            groups["today"].append(client)
        else:
            groups["upcoming"].append(client)
    return groups


def recent_clients(clients: list[dict], limit: int = 5) -> list[dict]:
    return sorted(clients, key=lambda client: client["updated_at"], reverse=True)[:limit]
