from app.config import get_settings
from app.db import get_connection, initialize_database, legacy_mojibake
from app.formatting import format_compact_money, format_money
from app.repository import list_clients


MOJIBAKE_MARKERS = tuple(chr(codepoint) for codepoint in (0x00D0, 0x00D1, 0x00C2)) + (
    "\u0420\u045F",
    "\u0420\u045A",
    "\u0421\u0453",
)


def assert_no_mojibake(text: str) -> None:
    assert not any(marker in text for marker in MOJIBAKE_MARKERS)


def test_homepage_renders_clientboard(client):
    response = client.get("/")

    assert response.status_code == 200
    assert "ClientBoard" in response.text
    assert "Обзор заявок" in response.text
    assert "Открытые заявки" in response.text


def test_v2_pages_render(client):
    expected = {
        "/dashboard": "Обзор заявок",
        "/pipeline": "Воронка заявок",
        "/clients": "Клиенты",
        "/follow-ups": "Следующие действия",
        "/demo": "Демо-режим",
    }

    for path, marker in expected.items():
        response = client.get(path)
        assert response.status_code == 200
        assert marker in response.text
        assert_no_mojibake(response.text)


def test_homepage_has_clean_rendered_html(client):
    response = client.get("/")
    html = response.text.lower()

    assert "lorem ipsum" not in html
    assert "{{" not in response.text
    assert "{%" not in response.text
    assert "%}" not in response.text


def test_money_formatting_is_clear():
    assert format_money(2667000) == "2 667 000 ₽"
    assert format_money(96000) == "96 000 ₽"
    assert format_money(None) == "0 ₽"
    assert format_compact_money(2667000) == "2,7 млн ₽"
    assert format_compact_money(267000) == "267 тыс. ₽"


def test_overview_renders_product_analytics(client):
    response = client.get("/dashboard")

    assert response.status_code == 200
    assert "Разбор суммы" in response.text
    assert "Нагрузка по делам" in response.text
    assert "2667к ₽" not in response.text
    assert "2 667 000 ₽" in response.text


def test_database_initializes_and_seeds_demo_clients(tmp_path, monkeypatch):
    db_path = tmp_path / "seed-check.db"
    monkeypatch.setenv("CLIENTBOARD_DATABASE_PATH", str(db_path))

    settings = get_settings()
    initialize_database(settings.database_path)

    with get_connection(settings.database_path) as connection:
        clients = list_clients(connection)

    assert db_path.exists()
    assert len(clients) >= 8
    assert any(client["name"] == "Мария Соколова" for client in clients)
    assert_no_mojibake(" ".join(str(value) for client in clients for value in client.values()))


def test_database_repairs_known_corrupted_demo_rows(tmp_path, monkeypatch):
    db_path = tmp_path / "repair-check.db"
    monkeypatch.setenv("CLIENTBOARD_DATABASE_PATH", str(db_path))
    initialize_database(db_path)

    with get_connection(db_path) as connection:
        connection.execute(
            """
            INSERT INTO clients (
                name, contact, source, service, status, priority, budget,
                next_action, next_action_date, notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                legacy_mojibake("Виктория Белова"),
                "vika@example.ru",
                "manual",
                legacy_mojibake("Проверка v2 добавления"),
                "new",
                "high",
                220000,
                legacy_mojibake("Проверить сохранение"),
                "2026-05-19",
                legacy_mojibake("Создано во время ручной проверки."),
            ),
        )

    initialize_database(db_path)

    with get_connection(db_path) as connection:
        clients = list_clients(connection, q="Виктория")

    assert any(client["name"] == "Виктория Белова" for client in clients)
    assert_no_mojibake(" ".join(str(value) for client in clients for value in client.values()))


def test_post_clients_creates_client(client):
    response = client.post(
        "/clients",
        data={
            "name": "Nora Patel",
            "contact": "nora@example.com",
            "source": "referral",
            "service": "Website redesign inquiry",
            "status": "new",
            "priority": "high",
            "budget": "6400",
            "next_action": "Send discovery questionnaire",
            "next_action_date": "2026-05-18",
            "notes": "Referred by an existing client. Wants a fast proposal.",
        },
        headers={"Accept": "application/json"},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["ok"] is True
    assert payload["client"]["name"] == "Nora Patel"

    listing = client.get("/clients/list", params={"q": "Nora"})
    assert "Nora Patel" in listing.text


def test_clients_page_search_and_filters_render(client):
    response = client.get(
        "/clients/list",
        params={"q": "Мария", "status_filter": "estimate_sent", "priority_filter": "high", "source_filter": "website"},
    )

    assert response.status_code == 200
    assert "Мария Соколова" in response.text
    assert "Смета отправлена" in response.text


def test_invalid_client_creation_is_rejected(client):
    response = client.post(
        "/clients",
        data={
            "name": "",
            "contact": "",
            "source": "website",
            "service": "",
            "status": "unknown",
            "priority": "urgent",
            "budget": "not-a-number",
        },
        headers={"Accept": "application/json"},
    )

    assert response.status_code == 400
    payload = response.json()
    assert payload["ok"] is False
    assert set(payload["errors"]) >= {"name", "contact", "service", "status", "priority", "budget"}


def test_status_update_works(client):
    created = client.post(
        "/clients",
        data={
            "name": "Leo Kim",
            "contact": "+1 415 555 0199",
            "source": "manual",
            "service": "Flooring quote",
            "status": "new",
            "priority": "medium",
            "budget": "2800",
            "next_action": "Call to confirm measurements",
            "next_action_date": "2026-05-17",
            "notes": "Prefers morning calls.",
        },
        headers={"Accept": "application/json"},
    ).json()

    response = client.post(
        f"/clients/{created['client']['id']}/status",
        data={"status": "estimate_sent"},
        headers={"Accept": "application/json"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload["client"]["status"] == "estimate_sent"
    assert response.headers["content-type"].startswith("application/json")


def test_invalid_status_is_rejected(client):
    response = client.post(
        "/clients/1/status",
        data={"status": "bad_status"},
        headers={"Accept": "application/json"},
    )

    assert response.status_code == 400
    assert response.json()["ok"] is False


def test_followup_update_and_complete_work(client):
    created = client.post(
        "/clients",
        data={
            "name": "Алиса Романова",
            "contact": "alisa@example.ru",
            "source": "manual",
            "service": "Проверка дел",
            "status": "contacted",
            "priority": "medium",
            "budget": "120000",
            "next_action": "Первичный контакт",
            "next_action_date": "2026-05-18",
            "notes": "Тестовая запись для дел.",
        },
        headers={"Accept": "application/json"},
    ).json()

    client_id = created["client"]["id"]
    update_response = client.post(
        f"/clients/{client_id}/follow-up",
        data={
            "next_action": "Согласовать время звонка",
            "next_action_date": "2026-05-22",
            "priority": "high",
        },
        headers={"Accept": "application/json"},
    )

    assert update_response.status_code == 200
    update_payload = update_response.json()
    assert update_payload["ok"] is True
    assert update_payload["client"]["next_action"] == "Согласовать время звонка"
    assert update_payload["client"]["next_action_date"] == "2026-05-22"
    assert update_payload["client"]["priority"] == "high"

    complete_response = client.post(
        f"/clients/{client_id}/follow-up/complete",
        headers={"Accept": "application/json"},
    )

    assert complete_response.status_code == 200
    complete_payload = complete_response.json()
    assert complete_payload["ok"] is True
    assert complete_payload["client"]["next_action_date"] is None


def test_followups_page_form_fallback_updates_client(client):
    created = client.post(
        "/clients",
        data={
            "name": "Петр Фомин",
            "contact": "petr@example.ru",
            "source": "manual",
            "service": "Fallback проверка",
            "status": "new",
            "priority": "medium",
            "budget": "50000",
            "next_action": "Старое дело",
            "next_action_date": "2026-05-18",
            "notes": "Проверка обычной отправки формы.",
        },
        headers={"Accept": "application/json"},
    ).json()

    response = client.post(
        "/follow-ups",
        data={
            "client_id": str(created["client"]["id"]),
            "next_action": "Новое дело через обычную форму",
            "next_action_date": "2026-05-27",
            "priority": "high",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    detail = client.get(f"/clients/{created['client']['id']}", headers={"Accept": "application/json"}).json()
    assert detail["client"]["next_action"] == "Новое дело через обычную форму"
    assert detail["client"]["next_action_date"] == "2026-05-27"
    assert detail["client"]["priority"] == "high"


def test_invalid_followup_update_is_rejected(client):
    response = client.post(
        "/clients/1/follow-up",
        data={"next_action": "", "next_action_date": "bad-date", "priority": "urgent"},
        headers={"Accept": "application/json"},
    )

    assert response.status_code == 400
    payload = response.json()
    assert payload["ok"] is False
    assert set(payload["errors"]) >= {"next_action", "next_action_date", "priority"}


def test_missing_client_returns_404(client):
    response = client.get("/clients/999999")

    assert response.status_code == 404
