import sqlite3
from pathlib import Path

DB_PATH = Path("shop.db")
TODAY = "2026-12-15"  # фиксированная дата из shop.sql

def _conn():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def find_orders(email: str) -> dict:
    """Находит все заказы покупателя по email."""
    with _conn() as con:
        rows = con.execute("""
            SELECT o.id, c.title AS course, o.amount, o.status, o.created_at, o.progress_pct, o.comment
            FROM orders o
            JOIN customers u ON u.id = o.customer_id
            JOIN courses c ON c.id = o.course_id
            WHERE lower(u.email) = lower(?)
            ORDER BY o.created_at
        """, (email.strip(),)).fetchall()
    if not rows:
        return {"error": f"Заказы для email '{email}' не найдены."}
    return {"email": email, "orders": [dict(r) for r in rows]}

def get_order(order_id: str) -> dict:
    """Возвращает подробную информацию о заказе по его ID (например, A-102)."""
    with _conn() as con:
        row = con.execute("""
            SELECT o.id, u.name, u.email, c.title AS course, c.status AS course_status,
                   o.amount, o.status, o.created_at, o.progress_pct, o.comment,
                   cert.created_at AS certificate_date,
                   r.created_at AS refund_date, r.reason AS refund_reason
            FROM orders o
            JOIN customers u ON u.id = o.customer_id
            JOIN courses c ON c.id = o.course_id
            LEFT JOIN certificates cert ON cert.order_id = o.id
            LEFT JOIN refunds r ON r.order_id = o.id
            WHERE upper(o.id) = upper(?)
        """, (order_id.strip(),)).fetchone()
    if not row:
        return {"error": f"Заказ '{order_id}' не найден. Проверьте номер."}
    return dict(row)

def calculate_total_spent(email: str, status: str = "paid") -> dict:
    """Считает точную сумму заказов клиента кодом (чтобы модель не ошибалась в арифметике)."""
    with _conn() as con:
        row = con.execute("""
            SELECT COUNT(*) AS count, COALESCE(SUM(o.amount), 0) AS total_rub
            FROM orders o
            JOIN customers u ON u.id = o.customer_id
            WHERE lower(u.email) = lower(?) AND o.status = ?
        """, (email.strip(), status)).fetchone()
    return {"email": email, "status": status, "count": row["count"], "total_rub": row["total_rub"]}

def read_rules() -> str:
    """Читает файл rules.md с правилами магазина и условиями возврата."""
    return Path("rules.md").read_text(encoding="utf-8")

def read_courses() -> str:
    """Читает файл courses.md с описаниями курсов."""
    return Path("courses.md").read_text(encoding="utf-8")

def refund_order(order_id: str, reason: str) -> dict:
    """Оформляет возврат заказа. Проверяет базовые ограничения на стороне кода."""
    with _conn() as con:
        row = con.execute("""
            SELECT o.id, o.amount, o.status, o.progress_pct, o.created_at,
                   c.start_date, cert.id AS cert_id
            FROM orders o
            JOIN courses c ON c.id = o.course_id
            LEFT JOIN certificates cert ON cert.order_id = o.id
            WHERE upper(o.id) = upper(?)
        """, (order_id.strip(),)).fetchone()
        if not row:
            return {"ok": False, "error": f"Заказ '{order_id}' не найден."}
        if row["status"] != "paid":
            return {"ok": False, "error": f"Возврат невозможен: статус заказа '{row['status']}', а не 'paid'."}
        if row["cert_id"] is not None:
            return {"ok": False, "error": "Возврат невозможен: по заказу уже выдан сертификат."}
        # Правило из rules.md: если курс уже начался, возврат только при оплате >= 2026-12-01 и прогрессе < 30%
        if row["start_date"] <= TODAY:
            if row["created_at"] < "2026-12-01" or row["progress_pct"] >= 30:
                return {
                    "ok": False,
                    "error": (
                        f"Возврат невозможен по правилам: курс уже начался ({row['start_date']}), "
                        f"оплата {row['created_at']}, прогресс {row['progress_pct']}%."
                    ),
                }

        con.execute("UPDATE orders SET status = 'refunded' WHERE id = ?", (row["id"],))
        con.execute(
            "INSERT INTO refunds (order_id, amount, created_at, reason) VALUES (?, ?, ?, ?)",
            (row["id"], row["amount"], TODAY, reason[:200]),
        )
        con.commit()
    return {"ok": True, "order_id": row["id"], "refunded_amount": row["amount"], "date": TODAY}

# Схемы для передачи в LLM API
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "find_orders",
            "description": "Найти все заказы покупателя по его email.",
            "parameters": {
                "type": "object",
                "properties": {"email": {"type": "string", "description": "Email покупателя"}},
                "required": ["email"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Получить детали конкретного заказа по ID (например, A-102).",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string", "description": "Номер заказа, например A-102"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_total_spent",
            "description": "Точно посчитать сумму и количество заказов клиента по email и статусу (paid/refunded/cancelled).",
            "parameters": {
                "type": "object",
                "properties": {
                    "email": {"type": "string"},
                    "status": {"type": "string", "enum": ["paid", "refunded", "cancelled"], "default": "paid"},
                },
                "required": ["email"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_rules",
            "description": "Прочитать правила магазина и условия возврата из rules.md.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_courses",
            "description": "Прочитать описания курсов из courses.md.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "refund_order",
            "description": "Оформить возврат оплаченного заказа. Вызывай ТОЛЬКО после проверки rules.md и данных заказа.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "Номер заказа"},
                    "reason": {"type": "string", "description": "Причина возврата"},
                },
                "required": ["order_id", "reason"],
            },
        },
    },
]

TOOL_FUNCTIONS = {
    "find_orders": find_orders,
    "get_order": get_order,
    "calculate_total_spent": calculate_total_spent,
    "read_rules": read_rules,
    "read_courses": read_courses,
    "refund_order": refund_order,
}