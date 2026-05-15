import sqlite3
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    contact TEXT NOT NULL,
    source TEXT NOT NULL,
    service TEXT NOT NULL,
    status TEXT NOT NULL,
    priority TEXT NOT NULL,
    budget INTEGER,
    next_action TEXT NOT NULL,
    next_action_date TEXT,
    notes TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


SEED_CLIENTS = [
    {
        "name": "Мария Соколова",
        "contact": "+7 916 555-18-04",
        "source": "website",
        "service": "Смета на ремонт кухни",
        "status": "estimate_sent",
        "priority": "high",
        "budget": 1480000,
        "next_action": "Уточнить сроки поставки фасадов",
        "next_action_date": "2026-05-13",
        "notes": "Квартира в новостройке. Просит детальную смету до конца недели.",
    },
    {
        "name": "Елена Морозова",
        "contact": "+7 921 555-31-70",
        "source": "Telegram",
        "service": "Запись в студию лазерной эпиляции",
        "status": "scheduled",
        "priority": "medium",
        "budget": 54000,
        "next_action": "Отправить памятку перед визитом",
        "next_action_date": "2026-05-15",
        "notes": "Выбрала пакет на четыре процедуры, удобны вечерние окна после 18:00.",
    },
    {
        "name": "Антон Климов",
        "contact": "anton.klimov@example.ru",
        "source": "referral",
        "service": "Консультация клиники",
        "status": "contacted",
        "priority": "medium",
        "budget": 18000,
        "next_action": "Перезвонить после просмотра анкеты врачом",
        "next_action_date": "2026-05-14",
        "notes": "Пришел по рекомендации. Уточняет свободные окна на следующую неделю.",
    },
    {
        "name": "Дмитрий Волков",
        "contact": "+7 903 555-44-12",
        "source": "Avito",
        "service": "Расчет ремонта пола",
        "status": "new",
        "priority": "high",
        "budget": 360000,
        "next_action": "Запросить размеры комнат",
        "next_action_date": "2026-05-13",
        "notes": "Нужен износостойкий пол в квартире под аренду до заселения жильцов.",
    },
    {
        "name": "Ольга Никитина",
        "contact": "olga@nikitina-design.ru",
        "source": "manual",
        "service": "Дизайн-проект квартиры",
        "status": "estimate_sent",
        "priority": "high",
        "budget": 620000,
        "next_action": "Ответить на вопросы по коммерческому предложению",
        "next_action_date": "2026-05-16",
        "notes": "Клиент сравнивает два предложения, важны сроки и состав чертежей.",
    },
    {
        "name": "Ирина Павлова",
        "contact": "irina.pavlova@example.ru",
        "source": "repeat client",
        "service": "Заявка на учебный курс",
        "status": "won",
        "priority": "low",
        "budget": 96000,
        "next_action": "Отправить материалы для старта потока",
        "next_action_date": "2026-05-20",
        "notes": "Внесла предоплату за июньский поток, нужен счет для бухгалтерии.",
    },
    {
        "name": "Сергей Ларионов",
        "contact": "+7 999 555-20-86",
        "source": "website",
        "service": "Обновление ванной комнаты",
        "status": "lost",
        "priority": "low",
        "budget": 290000,
        "next_action": "Зафиксировать причину отказа",
        "next_action_date": "2026-05-12",
        "notes": "Выбрал подрядчика дешевле. Сохранить запись на случай возврата проекта.",
    },
    {
        "name": "Наталья Орлова",
        "contact": "natalia@studio-orlova.ru",
        "source": "referral",
        "service": "Подбор абонементов для студии",
        "status": "contacted",
        "priority": "medium",
        "budget": 135000,
        "next_action": "Отправить сравнение пакетов",
        "next_action_date": "2026-05-17",
        "notes": "Открывает небольшую wellness-студию, выбирает формат сопровождения.",
    },
]


def legacy_mojibake(text: str) -> str:
    return text.encode("utf-8").decode("latin1")


KNOWN_DEMO_REPAIRS = {
    "Maya Sterling": SEED_CLIENTS[0],
    "Iris Novak": SEED_CLIENTS[1],
    "Daniel Cho": SEED_CLIENTS[2],
    "Amina Brooks": SEED_CLIENTS[3],
    "Mateo Alvarez": SEED_CLIENTS[4],
    "Olivia Hart": SEED_CLIENTS[5],
    "Noah Bennett": SEED_CLIENTS[6],
    "Priya Shah": SEED_CLIENTS[7],
    legacy_mojibake("Виктория Белова"): {
        "name": "Виктория Белова",
        "contact": "vika@example.ru",
        "source": "manual",
        "service": "Проверка v2 добавления",
        "status": "new",
        "priority": "high",
        "budget": 220000,
        "next_action": "Проверить сохранение после обновления",
        "next_action_date": "2026-05-19",
        "notes": "Создано во время ручной проверки v2.",
    },
}


def get_connection(database_path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    return connection


def repair_known_demo_rows(connection: sqlite3.Connection) -> None:
    for old_name, clean_client in KNOWN_DEMO_REPAIRS.items():
        connection.execute(
            """
            UPDATE clients
            SET
                name = :name,
                contact = :contact,
                source = :source,
                service = :service,
                status = :status,
                priority = :priority,
                budget = :budget,
                next_action = :next_action,
                next_action_date = :next_action_date,
                notes = :notes,
                updated_at = CURRENT_TIMESTAMP
            WHERE name = :old_name
            """,
            {**clean_client, "old_name": old_name},
        )


def initialize_database(database_path: Path) -> None:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    with get_connection(database_path) as connection:
        connection.executescript(SCHEMA)
        existing = connection.execute("SELECT COUNT(*) AS count FROM clients").fetchone()["count"]
        if existing == 0:
            connection.executemany(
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
                SEED_CLIENTS,
            )
        else:
            repair_known_demo_rows(connection)
