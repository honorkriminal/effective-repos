# -*- coding: utf-8 -*-
"""
database.py — слой работы с базой данных SQLite (версия для супермаркета).

Хранит весь жизненный цикл товара:
    ПОСТАВКА → СКЛАД → вывоз → ПРИЛАВОК → касса → ПРОДАНО
                                   ↓
                              просрочка → СПИСАНО

У каждого товара два остатка: на складе (qty_warehouse) и на прилавке
(qty_shelf). Продажи оформляются чеком (касса). Учитывается срок годности.

GUI (app.py) обращается к данным только через функции этого модуля.
"""

import sqlite3
import os
import sys
import random
from datetime import date, timedelta

# Файл БД: рядом с .py, а при сборке в .exe — рядом с .exe.
if getattr(sys, "frozen", False):
    _BASE_DIR = os.path.dirname(sys.executable)
else:
    _BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(_BASE_DIR, "sklad.db")

# Типы операций движения товара (не продажи — продажи хранятся в receipts).
OP_SUPPLY = "Поставка"            # приход на склад
OP_TO_SHELF = "Вывоз на прилавок"  # склад → прилавок
OP_WRITEOFF = "Списание"          # списание (просрочка/порча)

LOC_WAREHOUSE = "Склад"
LOC_SHELF = "Прилавок"

# Виды денежных операций (журнал finance). delta: + приход, − расход.
FIN_SALE = "Продажа"        # деньги пришли от продажи
FIN_WRITEOFF = "Списание"   # деньги потеряны из-за просрочки/порчи
FIN_CREDIT = "Кредит"       # взяли кредит — деньги пришли, растёт долг
FIN_REPAY = "Погашение"     # погасили кредит — деньги ушли, долг уменьшился


def get_connection():
    """Открыть соединение с БД с Unicode-корректным поиском по кириллице."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    # Встроенный LIKE в SQLite не приводит кириллицу к нижнему регистру —
    # регистрируем свою функцию (см. поиск в get_products).
    conn.create_function("pylower", 1, lambda s: s.lower() if s else s)
    return conn


def init_db():
    """Создать таблицы (если их нет) и категории по умолчанию."""
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS categories (
            id   INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        )
    """)

    # Товар: два остатка + срок годности.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            name          TEXT    NOT NULL,
            category_id   INTEGER,
            qty_warehouse INTEGER NOT NULL DEFAULT 0,
            qty_shelf     INTEGER NOT NULL DEFAULT 0,
            price         REAL    NOT NULL DEFAULT 0,
            min_shelf     INTEGER NOT NULL DEFAULT 0,
            supplier      TEXT    DEFAULT '',
            expiry_date   TEXT    DEFAULT '',
            demand        INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (category_id) REFERENCES categories (id)
        )
    """)

    # Журнал движений (поставка / вывоз / списание). Продажи — отдельно.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS operations (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            op_type    TEXT    NOT NULL,
            amount     INTEGER NOT NULL,
            location   TEXT    DEFAULT '',
            op_date    TEXT    NOT NULL,
            FOREIGN KEY (product_id) REFERENCES products (id)
        )
    """)

    # Чек кассы (шапка) и его позиции.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS receipts (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT    NOT NULL,
            total      REAL    NOT NULL DEFAULT 0
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS receipt_items (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            receipt_id INTEGER NOT NULL,
            product_id INTEGER,
            name       TEXT    NOT NULL,
            qty        INTEGER NOT NULL,
            price      REAL    NOT NULL,
            line_sum   REAL    NOT NULL,
            FOREIGN KEY (receipt_id) REFERENCES receipts (id)
        )
    """)

    # Денежный журнал: каждое движение денег (продажа, потеря, кредит, погашение).
    cur.execute("""
        CREATE TABLE IF NOT EXISTS finance (
            id    INTEGER PRIMARY KEY AUTOINCREMENT,
            dt    TEXT NOT NULL,
            kind  TEXT NOT NULL,
            delta REAL NOT NULL,
            note  TEXT DEFAULT ''
        )
    """)

    # Упущенные продажи: спрос был, а товара на прилавке не хватило.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS lost_sales (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            dt         TEXT NOT NULL,
            product_id INTEGER,
            name       TEXT NOT NULL,
            qty        INTEGER NOT NULL,
            value      REAL NOT NULL
        )
    """)

    conn.commit()

    cur.execute("SELECT COUNT(*) FROM categories")
    if cur.fetchone()[0] == 0:
        for name in ["Молочное", "Бакалея", "Напитки", "Овощи и фрукты", "Бытовая химия"]:
            cur.execute("INSERT INTO categories (name) VALUES (?)", (name,))
        conn.commit()

    conn.close()


# ----------------------------------------------------------------------
# Категории
# ----------------------------------------------------------------------

def get_categories():
    conn = get_connection()
    rows = conn.execute("SELECT id, name FROM categories ORDER BY name").fetchall()
    conn.close()
    return rows


def add_category(name):
    name = (name or "").strip()
    if not name:
        raise ValueError("Название категории не может быть пустым")
    conn = get_connection()
    try:
        conn.execute("INSERT INTO categories (name) VALUES (?)", (name,))
        conn.commit()
    except sqlite3.IntegrityError:
        raise ValueError(f"Категория «{name}» уже существует")
    finally:
        conn.close()


# ----------------------------------------------------------------------
# Товары (CRUD)
# ----------------------------------------------------------------------

def _validate_product(name, qty_wh, qty_shelf, price, min_shelf, expiry, demand):
    """Проверить и привести типы данных товара. Бросает ValueError."""
    name = (name or "").strip()
    if not name:
        raise ValueError("Название товара не может быть пустым")
    try:
        qty_wh = int(qty_wh)
        qty_shelf = int(qty_shelf)
        min_shelf = int(min_shelf)
        demand = int(demand)
    except (ValueError, TypeError):
        raise ValueError("Количество должно быть целым числом")
    try:
        price = float(str(price).replace(",", "."))
    except (ValueError, TypeError):
        raise ValueError("Цена должна быть числом")
    if qty_wh < 0 or qty_shelf < 0 or min_shelf < 0 or demand < 0:
        raise ValueError("Количество не может быть отрицательным")
    if price < 0:
        raise ValueError("Цена не может быть отрицательной")
    expiry = (expiry or "").strip()
    if expiry:
        _check_date(expiry)
    return name, qty_wh, qty_shelf, price, min_shelf, expiry, demand


def _check_date(s):
    """Проверить, что строка — дата в формате ГГГГ-ММ-ДД."""
    try:
        date.fromisoformat(s)
    except ValueError:
        raise ValueError("Срок годности должен быть в формате ГГГГ-ММ-ДД")


def add_product(name, category_id, qty_wh, qty_shelf, price, min_shelf, supplier, expiry, demand=0):
    name, qty_wh, qty_shelf, price, min_shelf, expiry, demand = _validate_product(
        name, qty_wh, qty_shelf, price, min_shelf, expiry, demand)
    conn = get_connection()
    cur = conn.execute(
        """INSERT INTO products
           (name, category_id, qty_warehouse, qty_shelf, price, min_shelf, supplier, expiry_date, demand)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (name, category_id, qty_wh, qty_shelf, price, min_shelf, (supplier or "").strip(), expiry, demand),
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return new_id


def update_product(product_id, name, category_id, qty_wh, qty_shelf, price, min_shelf, supplier, expiry, demand=0):
    name, qty_wh, qty_shelf, price, min_shelf, expiry, demand = _validate_product(
        name, qty_wh, qty_shelf, price, min_shelf, expiry, demand)
    conn = get_connection()
    conn.execute(
        """UPDATE products
           SET name=?, category_id=?, qty_warehouse=?, qty_shelf=?, price=?,
               min_shelf=?, supplier=?, expiry_date=?, demand=?
           WHERE id=?""",
        (name, category_id, qty_wh, qty_shelf, price, min_shelf,
         (supplier or "").strip(), expiry, demand, product_id),
    )
    conn.commit()
    conn.close()


def delete_product(product_id):
    conn = get_connection()
    conn.execute("DELETE FROM operations WHERE product_id = ?", (product_id,))
    conn.commit()
    conn.close()
    # receipt_items не удаляем — это история продаж (product_id просто остаётся «висящим»).
    conn = get_connection()
    conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
    conn.commit()
    conn.close()


def get_products(search="", category_id=None):
    query = """
        SELECT p.id, p.name, c.name AS category, p.qty_warehouse, p.qty_shelf,
               p.price, p.min_shelf, p.supplier, p.expiry_date, p.demand, p.category_id
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.id
        WHERE 1 = 1
    """
    params = []
    if search:
        query += " AND pylower(p.name) LIKE pylower(?)"
        params.append(f"%{search}%")
    if category_id:
        query += " AND p.category_id = ?"
        params.append(category_id)
    query += " ORDER BY p.name"

    conn = get_connection()
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return rows


def get_product(product_id):
    conn = get_connection()
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    conn.close()
    return row


# ----------------------------------------------------------------------
# Движение товара: поставка, вывоз на прилавок, списание
# ----------------------------------------------------------------------

def _check_amount(amount):
    try:
        amount = int(amount)
    except (ValueError, TypeError):
        raise ValueError("Количество должно быть целым числом")
    if amount <= 0:
        raise ValueError("Количество должно быть больше нуля")
    return amount


def supply(product_id, amount, op_date=None):
    """Поставка: товар поступает на склад (+qty_warehouse)."""
    amount = _check_amount(amount)
    op_date = op_date or date.today().isoformat()
    conn = get_connection()
    conn.execute("UPDATE products SET qty_warehouse = qty_warehouse + ? WHERE id = ?",
                 (amount, product_id))
    conn.execute("""INSERT INTO operations (product_id, op_type, amount, location, op_date)
                    VALUES (?, ?, ?, ?, ?)""",
                 (product_id, OP_SUPPLY, amount, LOC_WAREHOUSE, op_date))
    conn.commit()
    conn.close()


def move_to_shelf(product_id, amount, op_date=None):
    """Вывоз на прилавок: склад → прилавок. Нельзя вывезти больше, чем на складе."""
    amount = _check_amount(amount)
    p = get_product(product_id)
    if p is None:
        raise ValueError("Товар не найден")
    if amount > p["qty_warehouse"]:
        raise ValueError(
            f"На складе только {p['qty_warehouse']} шт., нельзя вывезти {amount}")
    op_date = op_date or date.today().isoformat()
    conn = get_connection()
    conn.execute("""UPDATE products
                    SET qty_warehouse = qty_warehouse - ?, qty_shelf = qty_shelf + ?
                    WHERE id = ?""", (amount, amount, product_id))
    conn.execute("""INSERT INTO operations (product_id, op_type, amount, location, op_date)
                    VALUES (?, ?, ?, ?, ?)""",
                 (product_id, OP_TO_SHELF, amount, LOC_SHELF, op_date))
    conn.commit()
    conn.close()


def write_off(product_id, amount, location, op_date=None):
    """Списание (просрочка/порча) со склада или с прилавка."""
    amount = _check_amount(amount)
    if location not in (LOC_WAREHOUSE, LOC_SHELF):
        raise ValueError("Неверное место списания")
    p = get_product(product_id)
    if p is None:
        raise ValueError("Товар не найден")
    have = p["qty_warehouse"] if location == LOC_WAREHOUSE else p["qty_shelf"]
    if amount > have:
        raise ValueError(f"На «{location}» только {have} шт., нельзя списать {amount}")
    col = "qty_warehouse" if location == LOC_WAREHOUSE else "qty_shelf"
    op_date = op_date or date.today().isoformat()
    loss = round(amount * p["price"], 2)   # потерянные деньги = кол-во × цена
    conn = get_connection()
    conn.execute(f"UPDATE products SET {col} = {col} - ? WHERE id = ?", (amount, product_id))
    conn.execute("""INSERT INTO operations (product_id, op_type, amount, location, op_date)
                    VALUES (?, ?, ?, ?, ?)""",
                 (product_id, OP_WRITEOFF, amount, location, op_date))
    conn.execute("""INSERT INTO finance (dt, kind, delta, note) VALUES (?, ?, ?, ?)""",
                 (op_date, FIN_WRITEOFF, -loss, f"Списание: {p['name']} ({amount} шт.)"))
    conn.commit()
    conn.close()


# ----------------------------------------------------------------------
# Касса: продажа чеком
# ----------------------------------------------------------------------

def sell_cart(cart, created_at=None):
    """Оформить продажу (чек). cart — список (product_id, qty).

    Проверяет, что каждого товара хватает на прилавке, затем создаёт чек,
    списывает с прилавка и возвращает (receipt_id, total).
    Вся операция — в одной транзакции: при ошибке ничего не меняется.
    """
    if not cart:
        raise ValueError("Чек пустой — добавьте товары")

    # Складываем количества по одному товару (если добавлен несколько раз).
    merged = {}
    for product_id, qty in cart:
        qty = _check_amount(qty)
        merged[product_id] = merged.get(product_id, 0) + qty

    conn = get_connection()
    try:
        # Проверка наличия на прилавке.
        lines = []
        total = 0.0
        for product_id, qty in merged.items():
            row = conn.execute("SELECT name, qty_shelf, price FROM products WHERE id = ?",
                               (product_id,)).fetchone()
            if row is None:
                raise ValueError("Товар не найден")
            if qty > row["qty_shelf"]:
                raise ValueError(
                    f"«{row['name']}»: на прилавке только {row['qty_shelf']} шт., "
                    f"нельзя продать {qty}")
            line_sum = round(row["price"] * qty, 2)
            total += line_sum
            lines.append((product_id, row["name"], qty, row["price"], line_sum))

        total = round(total, 2)
        created_at = created_at or date.today().isoformat()
        cur = conn.execute("INSERT INTO receipts (created_at, total) VALUES (?, ?)",
                           (created_at, total))
        receipt_id = cur.lastrowid

        for product_id, name, qty, price, line_sum in lines:
            conn.execute("""INSERT INTO receipt_items
                            (receipt_id, product_id, name, qty, price, line_sum)
                            VALUES (?, ?, ?, ?, ?, ?)""",
                         (receipt_id, product_id, name, qty, price, line_sum))
            conn.execute("UPDATE products SET qty_shelf = qty_shelf - ? WHERE id = ?",
                         (qty, product_id))

        # Деньги от продажи приходят в баланс.
        conn.execute("""INSERT INTO finance (dt, kind, delta, note) VALUES (?, ?, ?, ?)""",
                     (created_at, FIN_SALE, total, f"Чек №{receipt_id}"))

        conn.commit()
        return receipt_id, total
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ----------------------------------------------------------------------
# Отчёты
# ----------------------------------------------------------------------

def get_low_shelf():
    """Товары, которых на прилавке мало (остаток ≤ минимума) — нужно вывезти со склада."""
    conn = get_connection()
    rows = conn.execute(
        """SELECT name, qty_shelf, min_shelf, qty_warehouse
           FROM products
           WHERE qty_shelf <= min_shelf
           ORDER BY qty_shelf ASC""").fetchall()
    conn.close()
    return rows


def get_expired(today=None):
    """Просроченные товары, у которых ещё есть остаток (склад+прилавок > 0)."""
    today = today or date.today().isoformat()
    conn = get_connection()
    rows = conn.execute(
        """SELECT name, expiry_date, qty_warehouse, qty_shelf
           FROM products
           WHERE expiry_date != '' AND expiry_date < ?
             AND (qty_warehouse + qty_shelf) > 0
           ORDER BY expiry_date ASC""", (today,)).fetchall()
    conn.close()
    return rows


def get_expiring_soon(today=None, days=3):
    """Товары, срок которых истекает в ближайшие N дней (но ещё не истёк)."""
    today = today or date.today().isoformat()
    limit = (date.fromisoformat(today) + timedelta(days=days)).isoformat()
    conn = get_connection()
    rows = conn.execute(
        """SELECT name, expiry_date, qty_warehouse, qty_shelf
           FROM products
           WHERE expiry_date != '' AND expiry_date >= ? AND expiry_date <= ?
             AND (qty_warehouse + qty_shelf) > 0
           ORDER BY expiry_date ASC""", (today, limit)).fetchall()
    conn.close()
    return rows


def get_sales_summary(date_from=None, date_to=None):
    """Сводка продаж за период: число чеков и сумма выручки."""
    conn = get_connection()
    q = "SELECT COUNT(*) AS receipts, COALESCE(SUM(total), 0) AS revenue FROM receipts WHERE 1=1"
    params = []
    if date_from:
        q += " AND created_at >= ?"; params.append(date_from)
    if date_to:
        q += " AND created_at <= ?"; params.append(date_to)
    row = conn.execute(q, params).fetchone()
    conn.close()
    return row


def get_top_sold(limit=5, date_from=None, date_to=None):
    """Самые продаваемые товары за период (по количеству)."""
    conn = get_connection()
    q = """SELECT ri.name, SUM(ri.qty) AS qty, SUM(ri.line_sum) AS revenue
           FROM receipt_items ri
           JOIN receipts r ON r.id = ri.receipt_id
           WHERE 1=1"""
    params = []
    if date_from:
        q += " AND r.created_at >= ?"; params.append(date_from)
    if date_to:
        q += " AND r.created_at <= ?"; params.append(date_to)
    q += " GROUP BY ri.name ORDER BY qty DESC LIMIT ?"
    params.append(limit)
    rows = conn.execute(q, params).fetchall()
    conn.close()
    return rows


def get_summary():
    """Общая сводка: позиций, единиц на складе/прилавке, стоимость остатков."""
    conn = get_connection()
    row = conn.execute(
        """SELECT COUNT(*) AS positions,
                  COALESCE(SUM(qty_warehouse), 0) AS total_wh,
                  COALESCE(SUM(qty_shelf), 0)     AS total_shelf,
                  COALESCE(SUM((qty_warehouse + qty_shelf) * price), 0) AS total_value
           FROM products""").fetchone()
    conn.close()
    return row


# ----------------------------------------------------------------------
# Финансы: баланс, кредиты, журнал денег
# ----------------------------------------------------------------------

def _check_money(amount):
    """Проверить сумму денег (положительное число)."""
    try:
        amount = float(str(amount).replace(",", "."))
    except (ValueError, TypeError):
        raise ValueError("Сумма должна быть числом")
    if amount <= 0:
        raise ValueError("Сумма должна быть больше нуля")
    return round(amount, 2)


def get_balance():
    """Текущий баланс (сколько денег есть) — сумма всех движений."""
    conn = get_connection()
    val = conn.execute("SELECT COALESCE(SUM(delta), 0) FROM finance").fetchone()[0]
    conn.close()
    return round(val, 2)


def get_debt():
    """Текущий долг по кредиту = взято в кредит − погашено."""
    conn = get_connection()
    val = conn.execute(
        "SELECT COALESCE(SUM(delta), 0) FROM finance WHERE kind IN (?, ?)",
        (FIN_CREDIT, FIN_REPAY)).fetchone()[0]
    conn.close()
    return round(val, 2)


def take_credit(amount, dt=None):
    """Взять кредит: деньги поступают в баланс, долг увеличивается."""
    amount = _check_money(amount)
    dt = dt or date.today().isoformat()
    conn = get_connection()
    conn.execute("INSERT INTO finance (dt, kind, delta, note) VALUES (?, ?, ?, ?)",
                 (dt, FIN_CREDIT, amount, "Получен кредит"))
    conn.commit()
    conn.close()


def repay_credit(amount, dt=None):
    """Погасить часть кредита: деньги уходят из баланса, долг уменьшается."""
    amount = _check_money(amount)
    debt = get_debt()
    if amount > debt:
        raise ValueError(f"Долг по кредиту всего {debt:.2f} руб., нельзя погасить {amount:.2f}")
    balance = get_balance()
    if amount > balance:
        raise ValueError(f"В кассе только {balance:.2f} руб., недостаточно для погашения")
    dt = dt or date.today().isoformat()
    conn = get_connection()
    conn.execute("INSERT INTO finance (dt, kind, delta, note) VALUES (?, ?, ?, ?)",
                 (dt, FIN_REPAY, -amount, "Погашение кредита"))
    conn.commit()
    conn.close()


def get_finance_summary():
    """Денежная сводка: баланс, приход от продаж, потери от списания, долг."""
    conn = get_connection()
    row = conn.execute(
        """SELECT COALESCE(SUM(delta), 0) AS balance,
                  COALESCE(SUM(CASE WHEN kind=? THEN delta END), 0)       AS revenue,
                  COALESCE(-SUM(CASE WHEN kind=? THEN delta END), 0)      AS spoilage,
                  COALESCE(SUM(CASE WHEN kind=? THEN delta END), 0)       AS credit_taken
           FROM finance""",
        (FIN_SALE, FIN_WRITEOFF, FIN_CREDIT)).fetchone()
    conn.close()
    return row


def get_finance_log(limit=200):
    """Журнал денежных операций (последние сверху)."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT dt, kind, delta, note FROM finance ORDER BY id DESC LIMIT ?",
        (limit,)).fetchall()
    conn.close()
    return rows


# ----------------------------------------------------------------------
# Спрос: генерация покупателей, моделирование дня, упущенные продажи
# ----------------------------------------------------------------------

def _record_lost(conn, dt, pid, name, qty, price):
    """Записать упущенную продажу (спрос был, товара не хватило)."""
    conn.execute(
        "INSERT INTO lost_sales (dt, product_id, name, qty, value) VALUES (?, ?, ?, ?, ?)",
        (dt, pid, name, qty, round(qty * price, 2)))


def restock_shelves(dt=None):
    """Автопополнение прилавка: для каждого товара довозим со склада на прилавок
    до уровня дневного спроса (но не больше, чем есть на складе).

    Цель пополнения = max(спрос, минимум на прилавке). Возвращает, сколько
    всего штук перенесено со склада на прилавок.
    """
    dt = dt or date.today().isoformat()
    moved = 0
    conn = get_connection()
    for p in get_products():
        target = max(p["demand"], p["min_shelf"])
        if target <= 0:
            continue
        need = target - p["qty_shelf"]
        if need <= 0:
            continue
        amount = min(need, p["qty_warehouse"])
        if amount <= 0:
            continue
        conn.execute(
            "UPDATE products SET qty_warehouse = qty_warehouse - ?, qty_shelf = qty_shelf + ? WHERE id = ?",
            (amount, amount, p["id"]))
        conn.execute(
            """INSERT INTO operations (product_id, op_type, amount, location, op_date)
               VALUES (?, ?, ?, ?, ?)""",
            (p["id"], OP_TO_SHELF, amount, LOC_SHELF, dt))
        moved += amount
    conn.commit()
    conn.close()
    return moved


def simulate_day(dt=None, variation=True, restock=True):
    """Смоделировать спрос за день: продать всё, что хотят и есть на прилавке,
    остальное записать как упущенные продажи.

    restock=True — перед продажей автоматически пополнить прилавок со склада;
    variation=True — спрос случайно колеблется около заданного (как в жизни);
    variation=False — спрос строго равен заданному (для тестов).
    Возвращает сводку: пополнено, выручка, продано шт., упущено шт. и на сколько руб.
    """
    dt = dt or date.today().isoformat()
    restocked = restock_shelves(dt) if restock else 0
    cart = []
    lost = []   # (pid, name, qty, value)
    for p in get_products():
        base = p["demand"]
        if base <= 0:
            continue
        if variation:
            demanded = max(0, int(round(base * random.uniform(0.5, 1.5))))
        else:
            demanded = base
        sold = min(demanded, p["qty_shelf"])
        if sold > 0:
            cart.append((p["id"], sold))
        miss = demanded - sold
        if miss > 0:
            lost.append((p["id"], p["name"], miss, round(miss * p["price"], 2)))

    revenue = 0.0
    if cart:
        _, revenue = sell_cart(cart, dt)

    conn = get_connection()
    for pid, name, qty, value in lost:
        conn.execute(
            "INSERT INTO lost_sales (dt, product_id, name, qty, value) VALUES (?, ?, ?, ?, ?)",
            (dt, pid, name, qty, value))
    conn.commit()
    conn.close()

    return {
        "restocked": restocked,
        "revenue": round(revenue, 2),
        "sold_units": sum(q for _, q in cart),
        "lost_units": sum(l[2] for l in lost),
        "lost_value": round(sum(l[3] for l in lost), 2),
        "lost_list": lost,
    }


def serve_customer(dt=None):
    """Авто-кассир: пришёл один покупатель. Хочет несколько товаров
    (чаще те, у кого выше спрос). Что есть на прилавке — продаём,
    чего не хватило — упущенная продажа."""
    dt = dt or date.today().isoformat()
    pool = [p for p in get_products() if p["demand"] > 0]
    if not pool:
        return {"revenue": 0.0, "sold_units": 0, "lost_units": 0, "lost_value": 0.0, "lost_list": []}

    # Выбираем 1–3 разных товара с вероятностью по величине спроса.
    k = min(len(pool), random.randint(1, 3))
    chosen = []
    rest = list(pool)
    for _ in range(k):
        weights = [p["demand"] for p in rest]
        pick = random.choices(rest, weights=weights, k=1)[0]
        chosen.append(pick)
        rest.remove(pick)

    cart = []
    lost = []
    for p in chosen:
        want = random.randint(1, max(1, p["demand"] // 3))
        sold = min(want, p["qty_shelf"])
        if sold > 0:
            cart.append((p["id"], sold))
        miss = want - sold
        if miss > 0:
            lost.append((p["id"], p["name"], miss, round(miss * p["price"], 2)))

    revenue = 0.0
    if cart:
        _, revenue = sell_cart(cart, dt)

    conn = get_connection()
    for pid, name, qty, value in lost:
        conn.execute(
            "INSERT INTO lost_sales (dt, product_id, name, qty, value) VALUES (?, ?, ?, ?, ?)",
            (dt, pid, name, qty, value))
    conn.commit()
    conn.close()

    return {
        "revenue": round(revenue, 2),
        "sold_units": sum(q for _, q in cart),
        "lost_units": sum(l[2] for l in lost),
        "lost_value": round(sum(l[3] for l in lost), 2),
        "lost_list": lost,
    }


def get_lost_sales_summary(date_from=None, date_to=None):
    """Сводка упущенных продаж: сколько штук и на какую сумму."""
    conn = get_connection()
    q = "SELECT COALESCE(SUM(qty),0) AS units, COALESCE(SUM(value),0) AS value FROM lost_sales WHERE 1=1"
    params = []
    if date_from:
        q += " AND dt >= ?"; params.append(date_from)
    if date_to:
        q += " AND dt <= ?"; params.append(date_to)
    row = conn.execute(q, params).fetchone()
    conn.close()
    return row


def get_lost_sales(limit=10):
    """Топ упущенных продаж по товарам (суммарно)."""
    conn = get_connection()
    rows = conn.execute(
        """SELECT name, SUM(qty) AS qty, SUM(value) AS value
           FROM lost_sales GROUP BY name ORDER BY value DESC LIMIT ?""",
        (limit,)).fetchall()
    conn.close()
    return rows
