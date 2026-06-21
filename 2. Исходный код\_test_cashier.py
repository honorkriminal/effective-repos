# -*- coding: utf-8 -*-
"""
_test_cashier.py — проверка логики кассы через реальный интерфейс.

Прогоняет сценарий продавца: добавление в чек по частям, контроль
«Доступно», возврат при удалении из чека, продажа всего прилавка.
Доказывает, что «резерв» не остаётся и товар не теряется.
"""

import os
import sys
import database
database.DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_test_cashier.db")
if os.path.exists(database.DB_PATH):
    os.remove(database.DB_PATH)
database.init_db()

cat = database.get_categories()[0]["id"]
pid = database.add_product("Бананы", cat, 0, 7, 1.40, 2, "", "")  # на прилавке 7

import app

# Подменяем диалоги, чтобы они не блокировали тест.
calls = []
class FakeMB:
    def showerror(self, *a, **k): calls.append(("error",) + a)
    def showinfo(self, *a, **k): calls.append(("info",) + a)
    def showwarning(self, *a, **k): calls.append(("warn",) + a)
    def askyesno(self, *a, **k): return True
app.messagebox = FakeMB()

passed = failed = 0
def check(name, cond):
    global passed, failed
    if cond: passed += 1; print(f"  [OK]   {name}")
    else: failed += 1; print(f"  [FAIL] {name}")

a = app.SkladApp()
a.update()
ct = a.cashier_tab
ct.refresh()

def available(pid):
    return int(ct.tree.item(str(pid))["values"][1])

print("== Касса: продать весь прилавок по частям ==")
check("В начале доступно 7", available(pid) == 7)

ct.tree.selection_set(str(pid)); ct.e_qty.delete(0, "end"); ct.e_qty.insert(0, "5")
ct.add_to_cart()
check("Добавили 5 → доступно 2", available(pid) == 2)
check("В чеке 5", ct.cart[pid][1] == 5)

ct.tree.selection_set(str(pid)); ct.e_qty.delete(0, "end"); ct.e_qty.insert(0, "2")
ct.add_to_cart()
check("Добавили остаток 2 → доступно 0", available(pid) == 0)
check("В чеке весь прилавок (7)", ct.cart[pid][1] == 7)

print("== Защита от превышения ==")
n = len(calls)
ct.tree.selection_set(str(pid)); ct.e_qty.delete(0, "end"); ct.e_qty.insert(0, "1")
ct.add_to_cart()
check("Сверх доступного — показана ошибка", any(c[0] == "error" for c in calls[n:]))
check("Чек не изменился (всё ещё 7)", ct.cart[pid][1] == 7)

print("== Удаление из чека возвращает доступное ==")
ct.cart_tree.selection_set(str(pid))
ct.remove_item()
check("После удаления доступно снова 7", available(pid) == 7)
check("Чек пуст", pid not in ct.cart)

print("== Продажа всего прилавка (ничего не теряется) ==")
ct.tree.selection_set(str(pid)); ct.e_qty.delete(0, "end"); ct.e_qty.insert(0, "7")
ct.add_to_cart()
ct.checkout()
p = database.get_product(pid)
check("После продажи на прилавке 0 (продали всё)", p["qty_shelf"] == 0)
ss = database.get_sales_summary()
check("Выручка = 7 × 1.40 = 9.80", abs(ss["revenue"] - 9.80) < 1e-6)
check("Оформлен ровно 1 чек", ss["receipts"] == 1)
check("Чек после продажи пуст", len(ct.cart) == 0)

a.destroy()
if os.path.exists(database.DB_PATH):
    os.remove(database.DB_PATH)
print(f"\nИТОГО: пройдено {passed}, провалено {failed}")
sys.exit(1 if failed else 0)
