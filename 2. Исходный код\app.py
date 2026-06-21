# -*- coding: utf-8 -*-
"""
app.py — графический интерфейс «СкладУчёт. Супермаркет» (Tkinter).

Три вкладки:
  • Товары — склад и прилавок, срок годности, операции движения товара;
  • Касса  — продажа чеком (корзина), расчёт итога;
  • Отчёты — выручка, просрочка, дефицит на прилавке, топ продаж.

Интерфейс работает с данными только через модуль database.py.
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import date

import database


# ======================================================================
# Вспомогательные диалоги
# ======================================================================

class ProductDialog(tk.Toplevel):
    """Форма создания/редактирования товара (все поля, включая два остатка и срок)."""

    def __init__(self, master, on_save, product=None):
        super().__init__(master)
        self.on_save = on_save
        self.product = product
        self.title("Редактирование товара" if product else "Новый товар")
        self.resizable(False, False)
        self.grab_set()
        self.transient(master)
        self.categories = database.get_categories()
        self._build()
        if product:
            self._fill()

    def _row(self, frm, r, label):
        ttk.Label(frm, text=label).grid(row=r, column=0, sticky="w", pady=4)
        e = ttk.Entry(frm, width=30)
        e.grid(row=r, column=1, pady=4)
        return e

    def _build(self):
        frm = ttk.Frame(self, padding=15)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Название:").grid(row=0, column=0, sticky="w", pady=4)
        self.e_name = ttk.Entry(frm, width=30)
        self.e_name.grid(row=0, column=1, pady=4)

        ttk.Label(frm, text="Категория:").grid(row=1, column=0, sticky="w", pady=4)
        self.cb_cat = ttk.Combobox(frm, width=27, state="readonly",
                                   values=[c["name"] for c in self.categories])
        self.cb_cat.grid(row=1, column=1, pady=4)
        if self.categories:
            self.cb_cat.current(0)

        self.e_wh = self._row(frm, 2, "На складе, шт.:")
        self.e_shelf = self._row(frm, 3, "На прилавке, шт.:")
        self.e_price = self._row(frm, 4, "Цена за ед., руб.:")
        self.e_min = self._row(frm, 5, "Мин. на прилавке, шт.:")
        self.e_supplier = self._row(frm, 6, "Поставщик:")
        self.e_expiry = self._row(frm, 7, "Срок годности (ГГГГ-ММ-ДД):")
        self.e_demand = self._row(frm, 8, "Спрос в день, шт.:")

        for e in (self.e_wh, self.e_shelf, self.e_price, self.e_min, self.e_demand):
            e.insert(0, "0")

        btns = ttk.Frame(frm)
        btns.grid(row=9, column=0, columnspan=2, pady=(14, 0))
        ttk.Button(btns, text="Сохранить", command=self._save).pack(side="left", padx=5)
        ttk.Button(btns, text="Отмена", command=self.destroy).pack(side="left", padx=5)
        self.e_name.focus_set()

    def _fill(self):
        p = self.product
        def setv(entry, val):
            entry.delete(0, "end"); entry.insert(0, str(val))
        setv(self.e_name, p["name"])
        setv(self.e_wh, p["qty_warehouse"])
        setv(self.e_shelf, p["qty_shelf"])
        setv(self.e_price, p["price"])
        setv(self.e_min, p["min_shelf"])
        self.e_supplier.insert(0, p["supplier"] or "")
        self.e_expiry.insert(0, p["expiry_date"] or "")
        setv(self.e_demand, p["demand"])
        for i, c in enumerate(self.categories):
            if c["id"] == p["category_id"]:
                self.cb_cat.current(i)
                break

    def _cat_id(self):
        idx = self.cb_cat.current()
        return self.categories[idx]["id"] if idx >= 0 and self.categories else None

    def _save(self):
        try:
            args = (self.e_name.get(), self._cat_id(), self.e_wh.get(), self.e_shelf.get(),
                    self.e_price.get(), self.e_min.get(), self.e_supplier.get(), self.e_expiry.get(),
                    self.e_demand.get())
            if self.product:
                database.update_product(self.product["id"], *args)
            else:
                database.add_product(*args)
        except ValueError as err:
            messagebox.showerror("Ошибка ввода", str(err), parent=self)
            return
        self.on_save()
        self.destroy()


class AmountDialog(tk.Toplevel):
    """Универсальный диалог ввода количества (поставка / вывоз / списание)."""

    def __init__(self, master, title, info, on_ok, with_location=False):
        super().__init__(master)
        self.on_ok = on_ok
        self.title(title)
        self.resizable(False, False)
        self.grab_set()
        self.transient(master)

        frm = ttk.Frame(self, padding=15)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=info).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))

        ttk.Label(frm, text="Количество, шт.:").grid(row=1, column=0, sticky="w", pady=4)
        self.e_amount = ttk.Entry(frm, width=14)
        self.e_amount.grid(row=1, column=1, pady=4, sticky="w")
        self.e_amount.focus_set()

        self.cb_loc = None
        if with_location:
            ttk.Label(frm, text="Откуда списать:").grid(row=2, column=0, sticky="w", pady=4)
            self.cb_loc = ttk.Combobox(frm, width=12, state="readonly",
                                       values=[database.LOC_SHELF, database.LOC_WAREHOUSE])
            self.cb_loc.current(0)
            self.cb_loc.grid(row=2, column=1, pady=4, sticky="w")

        btns = ttk.Frame(frm)
        btns.grid(row=3, column=0, columnspan=2, pady=(14, 0))
        ttk.Button(btns, text="Подтвердить", command=self._ok).pack(side="left", padx=5)
        ttk.Button(btns, text="Отмена", command=self.destroy).pack(side="left", padx=5)

    def _ok(self):
        try:
            loc = self.cb_loc.get() if self.cb_loc else None
            self.on_ok(self.e_amount.get(), loc)
        except ValueError as err:
            messagebox.showerror("Ошибка", str(err), parent=self)
            return
        self.destroy()


class MoneyDialog(tk.Toplevel):
    """Диалог ввода денежной суммы (взять/погасить кредит)."""

    def __init__(self, master, title, info, on_ok):
        super().__init__(master)
        self.on_ok = on_ok
        self.title(title)
        self.resizable(False, False)
        self.grab_set()
        self.transient(master)

        frm = ttk.Frame(self, padding=15)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=info).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        ttk.Label(frm, text="Сумма, руб.:").grid(row=1, column=0, sticky="w", pady=4)
        self.e = ttk.Entry(frm, width=14)
        self.e.grid(row=1, column=1, pady=4, sticky="w")
        self.e.focus_set()

        b = ttk.Frame(frm)
        b.grid(row=2, column=0, columnspan=2, pady=(14, 0))
        ttk.Button(b, text="Подтвердить", command=self._ok).pack(side="left", padx=5)
        ttk.Button(b, text="Отмена", command=self.destroy).pack(side="left", padx=5)

    def _ok(self):
        try:
            self.on_ok(self.e.get())
        except ValueError as err:
            messagebox.showerror("Ошибка", str(err), parent=self)
            return
        self.destroy()


# ======================================================================
# Вкладка «Товары»
# ======================================================================

class ProductsTab(ttk.Frame):
    COLUMNS = [
        ("id", "ID", 40), ("name", "Название", 200), ("category", "Категория", 105),
        ("warehouse", "Склад", 65), ("shelf", "Прилавок", 75), ("price", "Цена", 65),
        ("min_shelf", "Мин.прил.", 70), ("demand", "Спрос/д", 65),
        ("expiry", "Срок годн.", 95), ("supplier", "Поставщик", 120),
    ]

    def __init__(self, master, app):
        super().__init__(master, padding=8)
        self.app = app
        self._build_toolbar()
        self._build_table()

    def _build_toolbar(self):
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="Поиск:").pack(side="left")
        self.var_search = tk.StringVar()
        self.var_search.trace_add("write", lambda *_: self.refresh())
        ttk.Entry(bar, textvariable=self.var_search, width=18).pack(side="left", padx=(4, 10))
        ttk.Label(bar, text="Категория:").pack(side="left")
        self.var_cat = tk.StringVar(value="Все")
        self.cb = ttk.Combobox(bar, textvariable=self.var_cat, width=14, state="readonly",
                               values=["Все"] + [c["name"] for c in database.get_categories()])
        self.cb.pack(side="left", padx=(4, 10))
        self.cb.bind("<<ComboboxSelected>>", lambda *_: self.refresh())

        ttk.Button(bar, text="Добавить", command=self.add).pack(side="left", padx=2)
        ttk.Button(bar, text="Изменить", command=self.edit).pack(side="left", padx=2)
        ttk.Button(bar, text="Удалить", command=self.delete).pack(side="left", padx=2)
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=6)
        ttk.Button(bar, text="Поставка", command=self.supply).pack(side="left", padx=2)
        ttk.Button(bar, text="На прилавок", command=self.to_shelf).pack(side="left", padx=2)
        ttk.Button(bar, text="Списать", command=self.write_off).pack(side="left", padx=2)

    def _build_table(self):
        wrap = ttk.Frame(self)
        wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(wrap, columns=[c[0] for c in self.COLUMNS],
                                 show="headings", selectmode="browse")
        for key, title, w in self.COLUMNS:
            anchor = "center" if key in ("id", "warehouse", "shelf", "price", "min_shelf", "demand", "expiry") else "w"
            self.tree.heading(key, text=title)
            self.tree.column(key, width=w, anchor=anchor)
        self.tree.tag_configure("expired", background="#ffb3b3")     # просрочено — красный
        self.tree.tag_configure("soon", background="#ffe0a3")        # скоро истекает — оранжевый
        self.tree.tag_configure("low", background="#cfe8ff")         # мало на прилавке — голубой
        sc = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sc.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sc.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda *_: self.edit())

        legend = ttk.Frame(self)
        legend.pack(fill="x", pady=(6, 0))
        for color, text in [("#ffb3b3", "просрочено"), ("#ffe0a3", "скоро истекает"),
                            ("#cfe8ff", "мало на прилавке")]:
            tk.Label(legend, text="  ", background=color).pack(side="left", padx=(8, 3))
            ttk.Label(legend, text=text).pack(side="left")

    # --- данные ---
    def _cat_id(self):
        name = self.var_cat.get()
        if name == "Все":
            return None
        for c in database.get_categories():
            if c["name"] == name:
                return c["id"]
        return None

    def refresh(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        today = date.today().isoformat()
        from datetime import timedelta
        soon_limit = (date.today() + timedelta(days=3)).isoformat()
        for p in database.get_products(self.var_search.get().strip(), self._cat_id()):
            exp = p["expiry_date"] or ""
            tags = ()
            if exp and exp < today:
                tags = ("expired",)
            elif exp and exp <= soon_limit:
                tags = ("soon",)
            elif p["qty_shelf"] <= p["min_shelf"]:
                tags = ("low",)
            self.tree.insert("", "end", iid=p["id"], values=(
                p["id"], p["name"], p["category"] or "—", p["qty_warehouse"], p["qty_shelf"],
                f"{p['price']:.2f}", p["min_shelf"], p["demand"], exp or "—", p["supplier"] or ""), tags=tags)
        self.app.update_status()

    def _selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Нет выбора", "Сначала выберите товар в таблице.")
            return None
        return database.get_product(int(sel[0]))

    def add(self):
        ProductDialog(self, on_save=self.app.refresh_all)

    def edit(self):
        p = self._selected()
        if p:
            ProductDialog(self, on_save=self.app.refresh_all, product=p)

    def delete(self):
        p = self._selected()
        if p and messagebox.askyesno("Подтверждение", f"Удалить товар «{p['name']}»?"):
            database.delete_product(p["id"])
            self.app.refresh_all()

    def supply(self):
        p = self._selected()
        if not p:
            return
        AmountDialog(self, "Поставка на склад", f"Товар: {p['name']}\nНа складе сейчас: {p['qty_warehouse']} шт.",
                     lambda amt, loc: (database.supply(p["id"], amt), self.app.refresh_all()))

    def to_shelf(self):
        p = self._selected()
        if not p:
            return
        AmountDialog(self, "Вывоз на прилавок",
                     f"Товар: {p['name']}\nНа складе: {p['qty_warehouse']} шт., на прилавке: {p['qty_shelf']} шт.",
                     lambda amt, loc: (database.move_to_shelf(p["id"], amt), self.app.refresh_all()))

    def write_off(self):
        p = self._selected()
        if not p:
            return
        AmountDialog(self, "Списание (просрочка/порча)",
                     f"Товар: {p['name']}\nСклад: {p['qty_warehouse']}, прилавок: {p['qty_shelf']}",
                     lambda amt, loc: (database.write_off(p["id"], amt, loc), self.app.refresh_all()),
                     with_location=True)


# ======================================================================
# Вкладка «Касса»
# ======================================================================

class CashierTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=8)
        self.app = app
        self.cart = {}   # product_id -> [name, qty, price]
        self._build()

    def _build(self):
        # Нижняя панель «Спрос» — пакуется первой (side=bottom), чтобы занять
        # место внизу, а списки заполнили область выше.
        sim = ttk.Frame(self)
        sim.pack(side="bottom", fill="x", pady=(8, 0))
        ttk.Button(sim, text="Пополнить прилавки",
                   command=self.restock).pack(side="left", padx=(0, 4))
        ttk.Button(sim, text="Смоделировать день",
                   command=self.simulate_day).pack(side="left", padx=4)
        ttk.Button(sim, text="Следующий покупатель (авто)",
                   command=self.next_customer).pack(side="left", padx=4)
        ttk.Label(sim, text="— спрос генерируется по товарам; прилавок пополняется со склада",
                  foreground="#6E6E6E").pack(side="left", padx=8)

        # Левая часть — товары на прилавке.
        left = ttk.Labelframe(self, text="Товары на прилавке", padding=6)
        left.pack(side="left", fill="both", expand=True, padx=(0, 6))

        top = ttk.Frame(left)
        top.pack(fill="x", pady=(0, 4))
        ttk.Label(top, text="Поиск:").pack(side="left")
        self.var_search = tk.StringVar()
        self.var_search.trace_add("write", lambda *_: self.refresh())
        ttk.Entry(top, textvariable=self.var_search, width=22).pack(side="left", padx=4)

        cols = [("name", "Товар", 200), ("shelf", "Доступно", 90), ("price", "Цена", 80)]
        self.tree = ttk.Treeview(left, columns=[c[0] for c in cols], show="headings", selectmode="browse")
        for k, t, w in cols:
            self.tree.heading(k, text=t)
            self.tree.column(k, width=w, anchor="center" if k != "name" else "w")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda *_: self.add_to_cart())

        add = ttk.Frame(left)
        add.pack(fill="x", pady=(6, 0))
        ttk.Label(add, text="Кол-во:").pack(side="left")
        self.e_qty = ttk.Entry(add, width=6)
        self.e_qty.insert(0, "1")
        self.e_qty.pack(side="left", padx=4)
        ttk.Button(add, text="Добавить в чек  →", command=self.add_to_cart).pack(side="left", padx=4)

        # Правая часть — чек.
        right = ttk.Labelframe(self, text="Чек", padding=6)
        right.pack(side="right", fill="both", expand=True)

        ccols = [("name", "Товар", 180), ("qty", "Кол-во", 70), ("price", "Цена", 70), ("sum", "Сумма", 90)]
        self.cart_tree = ttk.Treeview(right, columns=[c[0] for c in ccols], show="headings", selectmode="browse")
        for k, t, w in ccols:
            self.cart_tree.heading(k, text=t)
            self.cart_tree.column(k, width=w, anchor="center" if k != "name" else "w")
        self.cart_tree.pack(fill="both", expand=True)

        self.var_total = tk.StringVar(value="ИТОГО: 0.00 руб.")
        ttk.Label(right, textvariable=self.var_total, font=("Segoe UI", 14, "bold")).pack(
            anchor="e", pady=(8, 4))

        cbtns = ttk.Frame(right)
        cbtns.pack(fill="x")
        ttk.Button(cbtns, text="Убрать позицию", command=self.remove_item).pack(side="left", padx=2)
        ttk.Button(cbtns, text="Очистить чек", command=self.clear_cart).pack(side="left", padx=2)
        ttk.Button(cbtns, text="ПРОБИТЬ ЧЕК", command=self.checkout).pack(side="right", padx=2)

    def refresh(self):
        """Показать товары прилавка с учётом отложенного в чек:
        «Доступно» = остаток на прилавке − уже добавлено в чек."""
        sel = self.tree.selection()
        keep = sel[0] if sel else None
        for r in self.tree.get_children():
            self.tree.delete(r)
        for p in database.get_products(self.var_search.get().strip()):
            if p["qty_shelf"] <= 0:
                continue
            reserved = self.cart.get(p["id"], [None, 0, None])[1]
            available = p["qty_shelf"] - reserved
            self.tree.insert("", "end", iid=p["id"],
                             values=(p["name"], available, f"{p['price']:.2f}"))
        if keep and self.tree.exists(keep):
            self.tree.selection_set(keep)

    def add_to_cart(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Нет выбора", "Выберите товар на прилавке.")
            return
        pid = int(sel[0])
        p = database.get_product(pid)
        try:
            qty = int(self.e_qty.get())
            if qty <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Ошибка", "Количество должно быть целым числом больше нуля.")
            return
        in_cart = self.cart.get(pid, [p["name"], 0, p["price"]])[1]
        available = p["qty_shelf"] - in_cart
        if qty > available:
            messagebox.showerror(
                "Недостаточно",
                f"Доступно для продажи: {available} шт. "
                f"(на прилавке {p['qty_shelf']}, в чеке уже {in_cart}).")
            return
        self.cart[pid] = [p["name"], in_cart + qty, p["price"]]
        self.refresh()
        self._render_cart()

    def remove_item(self):
        """Убрать позицию из чека — количество возвращается в «Доступно»."""
        sel = self.cart_tree.selection()
        if not sel:
            messagebox.showinfo("Нет выбора", "Выберите позицию в чеке, чтобы убрать её.")
            return
        pid = int(sel[0])
        self.cart.pop(pid, None)
        self.refresh()
        self._render_cart()

    def clear_cart(self):
        self.cart.clear()
        self.refresh()
        self._render_cart()

    def _render_cart(self):
        for r in self.cart_tree.get_children():
            self.cart_tree.delete(r)
        total = 0.0
        for pid, (name, qty, price) in self.cart.items():
            line = round(price * qty, 2)
            total += line
            self.cart_tree.insert("", "end", iid=pid,
                                  values=(name, qty, f"{price:.2f}", f"{line:.2f}"))
        self.var_total.set(f"ИТОГО: {total:.2f} руб.")

    def checkout(self):
        if not self.cart:
            messagebox.showinfo("Пустой чек", "Добавьте товары в чек.")
            return
        items = [(pid, data[1]) for pid, data in self.cart.items()]
        try:
            receipt_id, total = database.sell_cart(items)
        except ValueError as err:
            messagebox.showerror("Ошибка продажи", str(err))
            return
        messagebox.showinfo("Чек пробит",
                            f"Чек №{receipt_id} оформлен.\nИтого к оплате: {total:.2f} руб.")
        self.clear_cart()
        self.app.refresh_all()

    # ---- симуляция спроса ----

    def _sim_report(self, title, res, day=False):
        if res["sold_units"] == 0 and res["lost_units"] == 0 and not res.get("restocked"):
            messagebox.showinfo(title, "Спрос не сгенерирован: задайте «спрос в день» "
                                       "у товаров (вкладка «Товары» → Изменить).")
            return
        head = "За день продано" if day else "Покупатель купил"
        msg = f"{head} {res['sold_units']} шт. на {res['revenue']:.2f} руб."
        if day and res.get("restocked"):
            msg = f"Со склада на прилавок пополнено {res['restocked']} шт.\n\n" + msg
        if res["lost_units"] > 0:
            names = ", ".join(f"{n} ({q} шт.)" for (_, n, q, _) in res["lost_list"])
            msg += (f"\n\nНе хватило на прилавке — упущено {res['lost_units']} шт. "
                    f"на {res['lost_value']:.2f} руб.:\n{names}")
        else:
            msg += "\n\nВесь спрос удовлетворён."
        messagebox.showinfo(title, msg)

    def restock(self):
        moved = database.restock_shelves()
        if moved > 0:
            messagebox.showinfo("Пополнение прилавков",
                                f"Со склада на прилавок перенесено {moved} шт.")
        else:
            messagebox.showinfo("Пополнение прилавков",
                                "Пополнять нечего: прилавки заполнены или склад пуст.")
        self.app.refresh_all()

    def next_customer(self):
        res = database.serve_customer()
        self._sim_report("Покупатель обслужен", res)
        self.app.refresh_all()

    def simulate_day(self):
        res = database.simulate_day()
        self._sim_report("Итоги дня", res, day=True)
        self.app.refresh_all()


# ======================================================================
# Вкладка «Отчёты»
# ======================================================================

class ReportsTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=10)
        self.app = app
        self._build()

    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill="x")
        ttk.Button(top, text="Обновить отчёты", command=self.refresh).pack(side="left")
        self.var_rev = tk.StringVar()
        ttk.Label(top, textvariable=self.var_rev, font=("Segoe UI", 12, "bold"),
                  foreground="#1C7293").pack(side="left", padx=20)
        self.var_lost = tk.StringVar()
        ttk.Label(top, textvariable=self.var_lost, font=("Segoe UI", 12, "bold"),
                  foreground="#A00000").pack(side="left", padx=10)

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, pady=(10, 0))

        self.t_expired = self._table(body, "Просрочка (есть остаток)",
                                     ["Товар", "Срок", "Склад", "Прилавок"], 0, 0)
        self.t_soon = self._table(body, "Скоро истекает (3 дня)",
                                  ["Товар", "Срок", "Склад", "Прилавок"], 0, 1)
        self.t_low = self._table(body, "Дефицит на прилавке",
                                 ["Товар", "Прилавок", "Минимум", "На складе"], 1, 0)
        self.t_top = self._table(body, "Топ продаж (по количеству)",
                                 ["Товар", "Продано", "Выручка"], 1, 1)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        body.rowconfigure(1, weight=1)

    def _table(self, parent, title, cols, r, c):
        lf = ttk.Labelframe(parent, text=title, padding=4)
        lf.grid(row=r, column=c, sticky="nsew", padx=5, pady=5)
        tree = ttk.Treeview(lf, columns=cols, show="headings", height=6, selectmode="none")
        for col in cols:
            tree.heading(col, text=col)
            tree.column(col, width=90, anchor="center" if col != "Товар" else "w")
        tree.pack(fill="both", expand=True)
        return tree

    def _fill(self, tree, rows):
        for r in tree.get_children():
            tree.delete(r)
        for row in rows:
            tree.insert("", "end", values=row)

    def refresh(self):
        today = date.today().isoformat()
        all_sales = database.get_sales_summary()
        today_sales = database.get_sales_summary(date_from=today, date_to=today)
        self.var_rev.set(
            f"Выручка сегодня: {today_sales['revenue']:.2f} руб. ({today_sales['receipts']} чек.)   |   "
            f"Всего: {all_sales['revenue']:.2f} руб. ({all_sales['receipts']} чек.)")
        lost = database.get_lost_sales_summary()
        self.var_lost.set(f"Упущено: {lost['units']} шт. на {lost['value']:.2f} руб.")

        self._fill(self.t_expired, [(r["name"], r["expiry_date"], r["qty_warehouse"], r["qty_shelf"])
                                    for r in database.get_expired(today)])
        self._fill(self.t_soon, [(r["name"], r["expiry_date"], r["qty_warehouse"], r["qty_shelf"])
                                 for r in database.get_expiring_soon(today, 3)])
        self._fill(self.t_low, [(r["name"], r["qty_shelf"], r["min_shelf"], r["qty_warehouse"])
                                for r in database.get_low_shelf()])
        self._fill(self.t_top, [(r["name"], r["qty"], f"{r['revenue']:.2f}")
                                for r in database.get_top_sold(8)])


# ======================================================================
# Вкладка «Финансы»
# ======================================================================

class FinanceTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=10)
        self.app = app
        self._build()

    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill="x")
        self.var_balance = tk.StringVar()
        ttk.Label(top, textvariable=self.var_balance, font=("Segoe UI", 20, "bold"),
                  foreground="#1F3864").pack(side="left")
        ttk.Button(top, text="Погасить кредит", command=self.repay).pack(side="right", padx=4)
        ttk.Button(top, text="Взять кредит", command=self.credit).pack(side="right", padx=4)

        stats = ttk.Frame(self)
        stats.pack(fill="x", pady=(12, 8))
        self.var_rev = tk.StringVar()
        self.var_loss = tk.StringVar()
        self.var_debt = tk.StringVar()
        ttk.Label(stats, textvariable=self.var_rev, font=("Segoe UI", 12, "bold"),
                  foreground="#1B7F3B").pack(side="left", padx=(0, 30))
        ttk.Label(stats, textvariable=self.var_loss, font=("Segoe UI", 12, "bold"),
                  foreground="#A00000").pack(side="left", padx=(0, 30))
        ttk.Label(stats, textvariable=self.var_debt, font=("Segoe UI", 12, "bold"),
                  foreground="#9A6B00").pack(side="left")

        lf = ttk.Labelframe(self, text="Журнал движения денег", padding=4)
        lf.pack(fill="both", expand=True)
        cols = [("dt", "Дата", 110), ("kind", "Операция", 150),
                ("delta", "Сумма, руб.", 130), ("note", "Примечание", 380)]
        self.tree = ttk.Treeview(lf, columns=[c[0] for c in cols], show="headings", selectmode="none")
        for k, t, w in cols:
            self.tree.heading(k, text=t)
            self.tree.column(k, width=w, anchor="w" if k in ("kind", "note") else "center")
        self.tree.tag_configure("plus", foreground="#1B7F3B")
        self.tree.tag_configure("minus", foreground="#A00000")
        sc = ttk.Scrollbar(lf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sc.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sc.pack(side="right", fill="y")

    def refresh(self):
        fs = database.get_finance_summary()
        self.var_balance.set(f"Баланс: {fs['balance']:.2f} руб.")
        self.var_rev.set(f"Пришло от продаж: +{fs['revenue']:.2f}")
        self.var_loss.set(f"Потери от списания: −{fs['spoilage']:.2f}")
        self.var_debt.set(f"Долг по кредиту: {database.get_debt():.2f}")
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in database.get_finance_log():
            plus = row["delta"] >= 0
            amt = f"+{row['delta']:.2f}" if plus else f"−{abs(row['delta']):.2f}"
            self.tree.insert("", "end", values=(row["dt"], row["kind"], amt, row["note"]),
                             tags=("plus" if plus else "minus",))

    def credit(self):
        MoneyDialog(self, "Взять кредит", "Введите сумму кредита.",
                    lambda v: (database.take_credit(v), self.app.refresh_all()))

    def repay(self):
        MoneyDialog(self, "Погасить кредит",
                    f"Текущий долг: {database.get_debt():.2f} руб.",
                    lambda v: (database.repay_credit(v), self.app.refresh_all()))


# ======================================================================
# Главное окно
# ======================================================================

class SkladApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("СкладУчёт. Супермаркет — склад, прилавок, касса")
        self.geometry("1340x680")
        self.minsize(1180, 560)
        database.init_db()

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True)
        self.products_tab = ProductsTab(self.nb, self)
        self.cashier_tab = CashierTab(self.nb, self)
        self.reports_tab = ReportsTab(self.nb, self)
        self.finance_tab = FinanceTab(self.nb, self)
        self.nb.add(self.products_tab, text="  Товары  ")
        self.nb.add(self.cashier_tab, text="  Касса  ")
        self.nb.add(self.reports_tab, text="  Отчёты  ")
        self.nb.add(self.finance_tab, text="  Финансы  ")
        self.nb.bind("<<NotebookTabChanged>>", lambda *_: self._on_tab())

        self.var_status = tk.StringVar()
        bar = ttk.Frame(self, relief="sunken", padding=(10, 4))
        bar.pack(fill="x", side="bottom")
        ttk.Label(bar, textvariable=self.var_status).pack(side="left")

        self.refresh_all()

    def _on_tab(self):
        current = self.nb.nametowidget(self.nb.select())
        if hasattr(current, "refresh"):
            current.refresh()

    def refresh_all(self):
        self.products_tab.refresh()
        self.cashier_tab.refresh()
        self.reports_tab.refresh()
        self.finance_tab.refresh()
        self.update_status()

    def update_status(self):
        s = database.get_summary()
        bal = database.get_balance()
        self.var_status.set(
            (f"Позиций: {s['positions']}   |   На складе: {s['total_wh']} ед.   |   "
             f"На прилавке: {s['total_shelf']} ед.   |   "
             f"Стоимость остатков: {s['total_value']:,.2f} руб.   |   "
             f"Баланс: {bal:,.2f} руб.").replace(",", " "))


def main():
    SkladApp().mainloop()


if __name__ == "__main__":
    main()
