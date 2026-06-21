# -*- coding: utf-8 -*-
"""
_test_db.py — автоматическая проверка слоя БД (версия для супермаркета).

Проверяет полный жизненный цикл товара: поставка → склад → вывоз на прилавок →
продажа через кассу → списание просрочки, а также отчёты и блокировки.

Запуск: python _test_db.py
"""

import os
import sys
from datetime import date, timedelta

import database
database.DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_test_sklad.db")

if os.path.exists(database.DB_PATH):
    os.remove(database.DB_PATH)

passed = 0
failed = 0


def check(name, condition):
    global passed, failed
    if condition:
        passed += 1
        print(f"  [OK]   {name}")
    else:
        failed += 1
        print(f"  [FAIL] {name}")


def expect_error(name, func):
    global passed, failed
    try:
        func()
        failed += 1
        print(f"  [FAIL] {name} — ожидалась ошибка, но её не было")
    except ValueError:
        passed += 1
        print(f"  [OK]   {name} — ошибка корректно поймана")


TODAY = date.today().isoformat()
YESTERDAY = (date.today() - timedelta(days=1)).isoformat()
SOON = (date.today() + timedelta(days=2)).isoformat()
FAR = (date.today() + timedelta(days=365)).isoformat()

print("== 1. Инициализация и категории ==")
database.init_db()
cats = database.get_categories()
check("Созданы категории по умолчанию (5 шт.)", len(cats) == 5)
cat_id = cats[0]["id"]

print("== 2. Добавление товара ==")
milk = database.add_product("Молоко 3.2%", cat_id, 0, 0, 1.20, 5, "Молзавод", SOON)
bread = database.add_product("Хлеб", cat_id, 0, 0, 0.80, 3, "Пекарня", FAR)
check("Два товара добавлены", len(database.get_products()) == 2)
check("Срок годности сохранён", database.get_product(milk)["expiry_date"] == SOON)

print("== 3. Поставка на склад ==")
database.supply(milk, 100, TODAY)
check("На складе 100 после поставки", database.get_product(milk)["qty_warehouse"] == 100)
check("На прилавке 0", database.get_product(milk)["qty_shelf"] == 0)

print("== 4. Вывоз на прилавок ==")
database.move_to_shelf(milk, 30, TODAY)
m = database.get_product(milk)
check("Склад 100-30=70", m["qty_warehouse"] == 70)
check("Прилавок 0+30=30", m["qty_shelf"] == 30)
expect_error("Нельзя вывезти больше, чем на складе",
             lambda: database.move_to_shelf(milk, 9999, TODAY))

print("== 5. Касса: продажа чеком ==")
database.supply(bread, 50, TODAY)
database.move_to_shelf(bread, 20, TODAY)
receipt_id, total = database.sell_cart([(milk, 5), (bread, 3)], TODAY)
# 5*1.20 + 3*0.80 = 6.00 + 2.40 = 8.40
check("Итог чека = 8.40", abs(total - 8.40) < 1e-6)
check("Молоко на прилавке 30-5=25", database.get_product(milk)["qty_shelf"] == 25)
check("Хлеб на прилавке 20-3=17", database.get_product(bread)["qty_shelf"] == 17)
expect_error("Нельзя продать больше, чем на прилавке",
             lambda: database.sell_cart([(milk, 9999)], TODAY))
expect_error("Пустой чек запрещён", lambda: database.sell_cart([], TODAY))

print("== 6. Транзакционность чека (атомарность) ==")
# Один товар есть, второго не хватает — весь чек должен откатиться.
before = database.get_product(milk)["qty_shelf"]
expect_error("Чек с недостающим товаром откатывается целиком",
             lambda: database.sell_cart([(milk, 2), (bread, 9999)], TODAY))
check("Остаток молока не изменился после отката", database.get_product(milk)["qty_shelf"] == before)

print("== 7. Списание просрочки ==")
database.write_off(milk, 4, database.LOC_SHELF, TODAY)
check("После списания с прилавка остаток уменьшился", database.get_product(milk)["qty_shelf"] == before - 4)
expect_error("Нельзя списать больше, чем есть",
             lambda: database.write_off(milk, 9999, database.LOC_SHELF, TODAY))
expect_error("Неверное место списания",
             lambda: database.write_off(milk, 1, "Луна", TODAY))

print("== 8. Отчёт: просрочка и скоро истекает ==")
# Сделаем хлеб просроченным.
b = database.get_product(bread)
database.update_product(bread, b["name"], b["category_id"], b["qty_warehouse"],
                        b["qty_shelf"], b["price"], b["min_shelf"], b["supplier"], YESTERDAY)
expired = database.get_expired(TODAY)
check("Хлеб попал в просрочку", any(r["name"] == "Хлеб" for r in expired))
soon = database.get_expiring_soon(TODAY, days=3)
check("Молоко попало в «скоро истекает» (срок +2 дня)", any(r["name"] == "Молоко 3.2%" for r in soon))

print("== 9. Отчёт: выручка и топ продаж ==")
ss = database.get_sales_summary()
check("Выручка > 0", ss["revenue"] > 0)
check("Хотя бы один чек", ss["receipts"] >= 1)
top = database.get_top_sold(limit=5)
check("Топ продаж не пустой", len(top) >= 1)

print("== 10. Обработка некорректного ввода ==")
expect_error("Пустое имя товара",
             lambda: database.add_product("", cat_id, 0, 0, 1, 0, "", ""))
expect_error("Текст вместо количества",
             lambda: database.add_product("X", cat_id, "abc", 0, 1, 0, "", ""))
expect_error("Отрицательная цена",
             lambda: database.add_product("X", cat_id, 0, 0, -5, 0, "", ""))
expect_error("Кривой формат даты",
             lambda: database.add_product("X", cat_id, 0, 0, 1, 0, "", "31.12.2026"))

print("== 11. Поиск по кириллице (регистр) ==")
found = database.get_products(search="молоко")
check("Поиск «молоко» находит «Молоко 3.2%»", any(r["name"] == "Молоко 3.2%" for r in found))

print("== 12. Сводка ==")
s = database.get_summary()
check("Сводка: 2 позиции", s["positions"] == 2)
check("Сводка: стоимость остатков > 0", s["total_value"] > 0)

print("== 13. Финансы: баланс, выручка, потери ==")
# До этого: продажа на 8.40 (+) и списание 4 шт. молока по 1.20 = 4.80 (−).
fs = database.get_finance_summary()
check("Выручка от продаж = 8.40", abs(fs["revenue"] - 8.40) < 1e-6)
check("Потери от списания = 4.80", abs(fs["spoilage"] - 4.80) < 1e-6)
check("Баланс = выручка − потери = 3.60", abs(database.get_balance() - 3.60) < 1e-6)

print("== 14. Кредит и погашение ==")
database.take_credit(500)
check("После кредита баланс 3.60 + 500 = 503.60", abs(database.get_balance() - 503.60) < 1e-6)
check("Долг = 500", abs(database.get_debt() - 500) < 1e-6)
database.repay_credit(200)
check("После погашения 200 долг = 300", abs(database.get_debt() - 300) < 1e-6)
check("Баланс 503.60 − 200 = 303.60", abs(database.get_balance() - 303.60) < 1e-6)
expect_error("Нельзя погасить больше долга", lambda: database.repay_credit(99999))
expect_error("Кредит на отрицательную сумму", lambda: database.take_credit(-5))

print("== 15. Спрос: моделирование дня (детерминированно) ==")
# Товар со спросом 10, а на прилавке только 4 → продаст 4, упустит 6.
hot = database.add_product("Ходовой товар", cat_id, 0, 4, 2.00, 0, "", "", 10)
res = database.simulate_day(variation=False)
check("Продан весь прилавок (4 шт.) → остаток 0", database.get_product(hot)["qty_shelf"] == 0)
check("Сводка: продано 4 шт.", res["sold_units"] == 4)
check("Сводка: упущено 6 шт.", res["lost_units"] == 6)
check("Упущено на 6 × 2.00 = 12.00 руб.", abs(res["lost_value"] - 12.00) < 1e-6)
ls = database.get_lost_sales_summary()
check("Отчёт упущенных: 6 шт.", ls["units"] == 6)
check("Отчёт упущенных: на 12.00 руб.", abs(ls["value"] - 12.00) < 1e-6)

print("== 16. Авто-кассир (покупатель) ==")
res2 = database.serve_customer()
check("Покупатель обслужен без ошибок", isinstance(res2, dict) and "revenue" in res2)
check("Проданное не отрицательно", res2["sold_units"] >= 0)

print("== 17. Автопополнение прилавка (со склада) ==")
rp = database.add_product("Пополняемый", cat_id, 20, 1, 1.00, 0, "", "", 10)  # склад 20, прилавок 1, спрос 10
moved = database.restock_shelves()
p = database.get_product(rp)
check("Прилавок пополнен до спроса (10)", p["qty_shelf"] == 10)
check("Со склада ушло 9 → осталось 11", p["qty_warehouse"] == 11)
check("Перенесено со склада ровно 9 шт.", moved == 9)

print("== 18. Сохранение между запусками ==")
check("Данные на месте", len(database.get_products()) == 4)

if os.path.exists(database.DB_PATH):
    os.remove(database.DB_PATH)

print(f"\nИТОГО: пройдено {passed}, провалено {failed}")
sys.exit(1 if failed else 0)
