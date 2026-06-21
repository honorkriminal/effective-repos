# -*- coding: utf-8 -*-
"""
seed_data.py — наполнение базы демонстрационными данными (супермаркет).

Создаёт товары с остатками на складе и прилавке, сроками годности
(часть просрочена, часть скоро истекает) и несколько демо-продаж,
чтобы на защите были видны все отчёты.

Запуск:  python seed_data.py
ВНИМАНИЕ: пересоздаёт базу sklad.db заново.
"""

import os
from datetime import date, timedelta
import database

if os.path.exists(database.DB_PATH):
    os.remove(database.DB_PATH)
database.init_db()

cats = {c["name"]: c["id"] for c in database.get_categories()}


def d(days):
    """Дата на N дней от сегодня в формате ГГГГ-ММ-ДД."""
    return (date.today() + timedelta(days=days)).isoformat()


# (название, категория, склад, прилавок, цена, мин.прилавок, поставщик, срок, спрос/день)
DEMO = [
    ("Молоко 3.2%",          "Молочное",        40, 12, 1.20, 8,  "Молзавод",   d(2),  8),   # скоро
    ("Кефир 1%",             "Молочное",        20, 6,  1.10, 6,  "Молзавод",   d(1),  5),   # скоро + дефицит
    ("Йогурт клубничный",    "Молочное",        15, 4,  0.90, 10, "Молзавод",   d(-1), 6),   # просрочка + дефицит
    ("Сыр Российский",       "Молочное",        10, 5,  6.50, 3,  "Сыркомбинат", d(30), 3),
    ("Хлеб белый",           "Бакалея",         25, 8,  0.80, 10, "Пекарня",    d(1),  10),  # скоро + дефицит
    ("Макароны",             "Бакалея",         60, 20, 1.30, 10, "ТД Бакалея", d(400), 4),
    ("Сахар 1 кг",           "Бакалея",         50, 15, 1.10, 10, "ТД Бакалея", d(420), 5),
    ("Вода питьевая 1.5 л",  "Напитки",         80, 30, 0.60, 15, "АкваПлюс",   d(200), 12),
    ("Сок апельсиновый",     "Напитки",         24, 9,  1.80, 6,  "АкваПлюс",   d(60), 6),
    ("Яблоки",               "Овощи и фрукты",  35, 14, 1.50, 10, "ФрешОпт",    d(5),  9),
    ("Бананы",               "Овощи и фрукты",  20, 7,  1.40, 8,  "ФрешОпт",    d(-1), 7),   # просрочка + дефицит
    ("Стиральный порошок",   "Бытовая химия",   18, 6,  7.80, 4,  "КлинПро",    "",    2),   # без срока
]

for name, cat, wh, shelf, price, mn, sup, exp, dem in DEMO:
    database.add_product(name, cats[cat], wh, shelf, price, mn, sup, exp, dem)

ids = {p["name"]: p["id"] for p in database.get_products()}

# Несколько демо-продаж (формируют выручку и приход денег).
database.sell_cart([(ids["Молоко 3.2%"], 3), (ids["Хлеб белый"], 2), (ids["Вода питьевая 1.5 л"], 2)])
database.sell_cart([(ids["Сок апельсиновый"], 1), (ids["Яблоки"], 4)])
database.sell_cart([(ids["Молоко 3.2%"], 2), (ids["Сахар 1 кг"], 1), (ids["Вода питьевая 1.5 л"], 3)])

# Финансы: взяли кредит на закупку и списали просроченный йогурт (потеря денег).
database.take_credit(500)
database.write_off(ids["Йогурт клубничный"], 4, database.LOC_SHELF)

# Смоделируем спрос за день БЕЗ автопополнения — чтобы в демо были видны
# упущенные продажи (нехватка на прилавке). В программе есть кнопка
# «Пополнить прилавки» и автопополнение внутри «Смоделировать день».
sim = database.simulate_day(variation=False, restock=False)

summary = database.get_summary()
sales = database.get_sales_summary()
fin = database.get_finance_summary()
lost = database.get_lost_sales_summary()
expired = database.get_expired()
soon = database.get_expiring_soon(days=3)
print(f"База наполнена: {summary['positions']} позиций, "
      f"склад {summary['total_wh']} ед., прилавок {summary['total_shelf']} ед.")
print(f"Продаж: {sales['receipts']} чек(ов) на сумму {sales['revenue']:.2f} руб.")
print(f"Финансы: баланс {fin['balance']:.2f} руб., приход от продаж {fin['revenue']:.2f}, "
      f"потери {fin['spoilage']:.2f}, долг {database.get_debt():.2f}")
print(f"Спрос за день: упущено {lost['units']} шт. на {lost['value']:.2f} руб.")
print(f"Просрочено: {len(expired)} ({', '.join(r['name'] for r in expired)})")
print(f"Скоро истекает: {len(soon)} ({', '.join(r['name'] for r in soon)})")
