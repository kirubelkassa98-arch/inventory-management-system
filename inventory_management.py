"""Inventory Management System - Python + CustomTkinter + SQLite
Install:  pip install customtkinter
Run:      python inventory_management.py
"""
import re
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox

import customtkinter as ctk

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

DB_FILE = "inventory.db"
CATEGORIES = ["Electronics", "Stationery", "Furniture", "Food & Beverage",
              "Clothing", "Tools", "Cleaning Supplies", "Other"]
UNITS = ["Piece", "Box", "Pack", "Kg", "Litre", "Set"]
LOW_STOCK = 10
COLUMNS = ("code", "name", "category", "quantity", "unit", "price", "supplier")
HEADINGS = ("Item Code", "Item Name", "Category", "Quantity", "Unit", "Unit Price", "Supplier")


# ----------------------------------------------------------------- database
class Database:
    def __init__(self, path=DB_FILE):
        self.conn = sqlite3.connect(path)
        self.conn.execute("""CREATE TABLE IF NOT EXISTS items (
            code TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
            quantity INTEGER NOT NULL, unit TEXT NOT NULL, price REAL NOT NULL,
            supplier TEXT NOT NULL)""")
        self.conn.commit()

    def all(self):
        return self.conn.execute("SELECT * FROM items ORDER BY code").fetchall()

    def search(self, term):
        like = f"%{term}%"
        return self.conn.execute(
            "SELECT * FROM items WHERE code LIKE ? OR name LIKE ? OR category LIKE ? "
            "OR supplier LIKE ? ORDER BY code", (like,) * 4).fetchall()

    def code_exists(self, code):
        return self.conn.execute("SELECT 1 FROM items WHERE lower(code)=lower(?)", (code,)).fetchone() is not None

    def name_exists(self, name, supplier, exclude_code=None):
        return self.conn.execute(
            "SELECT 1 FROM items WHERE lower(name)=lower(?) AND lower(supplier)=lower(?) AND code<>?",
            (name, supplier, exclude_code or "")).fetchone() is not None

    def add(self, rec):
        self.conn.execute("INSERT INTO items VALUES (?,?,?,?,?,?,?)", rec)
        self.conn.commit()

    def update(self, rec):
        code, *rest = rec
        self.conn.execute("UPDATE items SET name=?, category=?, quantity=?, unit=?, price=?, "
                          "supplier=? WHERE code=?", (*rest, code))
        self.conn.commit()

    def delete(self, codes):
        self.conn.executemany("DELETE FROM items WHERE code=?", [(c,) for c in codes])
        self.conn.commit()

    def stats(self):
        n, qty, val, low = self.conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(quantity),0), COALESCE(SUM(quantity*price),0), "
            "COALESCE(SUM(quantity<=?),0) FROM items", (LOW_STOCK,)).fetchone()
        return n, qty, val, low


# --------------------------------------------------------------------- app
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Inventory Management System")
        self.geometry("1200x740")
        self.minsize(1050, 650)
        self.db = Database()
        self.selected_code = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        self._build_header()
        self._build_stats()
        self._build_form()
        self._build_table()
        self.refresh()

    # ---- layout
    def _build_header(self):
        header = ctk.CTkFrame(self, corner_radius=0, fg_color="#1b5e4b", height=70)
        header.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(header, text="📦  Inventory Management System",
                     font=ctk.CTkFont(size=26, weight="bold"),
                     text_color="white").pack(pady=18)

    def _build_stats(self):
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", padx=15, pady=(12, 0))
        for c in range(4):
            bar.grid_columnconfigure(c, weight=1)
        self.stat_labels = []
        for c, (title, color) in enumerate([("Total Items", "#1f6aa5"), ("Total Units", "#2e8b57"),
                                            ("Stock Value", "#8e44ad"), ("Low Stock", "#c0392b")]):
            card = ctk.CTkFrame(bar, corner_radius=10, fg_color=color)
            card.grid(row=0, column=c, padx=6, sticky="ew")
            ctk.CTkLabel(card, text=title, text_color="white").pack(pady=(8, 0))
            lbl = ctk.CTkLabel(card, text="0", text_color="white",
                               font=ctk.CTkFont(size=20, weight="bold"))
            lbl.pack(pady=(0, 8))
            self.stat_labels.append(lbl)

    def _build_form(self):
        form = ctk.CTkFrame(self, corner_radius=12)
        form.grid(row=2, column=0, sticky="ew", padx=15, pady=10)
        for c in range(4):
            form.grid_columnconfigure(c, weight=1)

        self.var = {k: tk.StringVar() for k in COLUMNS}
        self.entries = {}

        def field(label, key, row, col, combo=None):
            frame = ctk.CTkFrame(form, fg_color="transparent")
            frame.grid(row=row, column=col, padx=10, pady=6, sticky="ew")
            frame.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(frame, text=label, anchor="w").grid(row=0, column=0, sticky="w")
            if combo:
                w = ctk.CTkComboBox(frame, values=combo, variable=self.var[key], state="readonly")
            else:
                w = ctk.CTkEntry(frame, textvariable=self.var[key])
            w.grid(row=1, column=0, sticky="ew")
            self.entries[key] = w

        field("Item Code *", "code", 0, 0)
        field("Item Name *", "name", 0, 1)
        field("Category *", "category", 0, 2, CATEGORIES)
        field("Supplier *", "supplier", 0, 3)
        field("Quantity *", "quantity", 1, 0)
        field("Unit *", "unit", 1, 1, UNITS)
        field("Unit Price *", "price", 1, 2)

        btns = ctk.CTkFrame(form, fg_color="transparent")
        btns.grid(row=2, column=0, columnspan=4, pady=(6, 12))
        for text, cmd, color in [
            ("Add Item", self.add_item, "#2e8b57"),
            ("Update", self.update_item, "#1f6aa5"),
            ("Delete Selected", self.delete_selected, "#c0392b"),
            ("Clear", self.clear_form, "#7f8c8d"),
        ]:
            ctk.CTkButton(btns, text=text, command=cmd, fg_color=color, width=140).pack(side="left", padx=8)

    def _build_table(self):
        box = ctk.CTkFrame(self, corner_radius=12)
        box.grid(row=3, column=0, sticky="nsew", padx=15, pady=(0, 15))
        box.grid_columnconfigure(0, weight=1)
        box.grid_rowconfigure(1, weight=1)

        search = ctk.CTkFrame(box, fg_color="transparent")
        search.grid(row=0, column=0, columnspan=2, sticky="ew", padx=10, pady=10)
        search.grid_columnconfigure(0, weight=1)
        self.search_var = tk.StringVar()
        e = ctk.CTkEntry(search, textvariable=self.search_var,
                         placeholder_text="Search by code, name, category or supplier...")
        e.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        e.bind("<Return>", lambda _e: self.search())
        ctk.CTkButton(search, text="Search", width=100, command=self.search).grid(row=0, column=1, padx=4)
        ctk.CTkButton(search, text="Show All", width=100, fg_color="#7f8c8d",
                      command=self.show_all).grid(row=0, column=2, padx=4)

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", rowheight=28, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"),
                        background="#1b5e4b", foreground="white")
        style.map("Treeview", background=[("selected", "#1f6aa5")])

        self.tree = ttk.Treeview(box, columns=COLUMNS, show="headings", selectmode="extended")
        widths = (90, 190, 140, 80, 70, 90, 170)
        for col, head, w in zip(COLUMNS, HEADINGS, widths):
            self.tree.heading(col, text=head)
            self.tree.column(col, width=w, anchor="w")
        self.tree.tag_configure("low", background="#fdecea", foreground="#a93226")
        self.tree.grid(row=1, column=0, sticky="nsew", padx=(10, 0), pady=(0, 10))
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        sb.grid(row=1, column=1, sticky="ns", padx=(0, 10), pady=(0, 10))
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        self.status = ctk.CTkLabel(box, text="", anchor="w")
        self.status.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 8))

    # ---- helpers
    def populate(self, rows):
        self.tree.delete(*self.tree.get_children())
        for r in rows:
            shown = (*r[:5], f"{r[5]:.2f}", r[6])
            tag = ("low",) if r[3] <= LOW_STOCK else ()
            self.tree.insert("", "end", iid=r[0], values=shown, tags=tag)
        self.status.configure(
            text=f"{len(rows)} record(s) shown   |   Red rows = low stock (≤ {LOW_STOCK} units)")

    def refresh(self):
        self.populate(self.db.all())
        n, qty, val, low = self.db.stats()
        for lbl, text in zip(self.stat_labels, (n, qty, f"{val:,.2f}", low)):
            lbl.configure(text=str(text))

    def read_form(self):
        """Return (record, error). Record is typed; error is a user-facing string or None."""
        raw = {k: self.var[k].get().strip() for k in COLUMNS}
        labels = dict(zip(COLUMNS, HEADINGS))
        missing = [labels[k] for k, v in raw.items() if not v]
        if missing:
            return None, "Please fill in: " + ", ".join(missing)
        if not re.fullmatch(r"\d+", raw["quantity"]):
            return None, "Quantity must be a whole number (0 or more)."
        try:
            price = float(raw["price"])
            if price < 0:
                raise ValueError
        except ValueError:
            return None, "Unit Price must be a number (0 or more)."
        return (raw["code"], raw["name"], raw["category"], int(raw["quantity"]),
                raw["unit"], price, raw["supplier"]), None

    # ---- actions
    def add_item(self):
        rec, err = self.read_form()
        if err:
            messagebox.showwarning("Invalid Data", err)
            return
        if self.db.code_exists(rec[0]):
            messagebox.showerror("Duplicate", f"Item code '{rec[0]}' already exists.")
            return
        if self.db.name_exists(rec[1], rec[6]):
            messagebox.showerror("Duplicate", f"'{rec[1]}' from supplier '{rec[6]}' already exists.")
            return
        self.db.add(rec)
        self.refresh()
        self.clear_form()
        messagebox.showinfo("Success", "Item added successfully!")

    def update_item(self):
        if not self.selected_code:
            messagebox.showwarning("No Selection", "Select an item in the table to update.")
            return
        rec, err = self.read_form()
        if err:
            messagebox.showwarning("Invalid Data", err)
            return
        if self.db.name_exists(rec[1], rec[6], exclude_code=rec[0]):
            messagebox.showerror("Duplicate", f"'{rec[1]}' from supplier '{rec[6]}' already exists.")
            return
        self.db.update(rec)
        self.refresh()
        self.clear_form()
        messagebox.showinfo("Success", "Item updated successfully!")

    def delete_selected(self):
        codes = self.tree.selection()
        if not codes:
            messagebox.showwarning("No Selection", "Select one or more items to delete.")
            return
        msg = (f"Delete item '{codes[0]}'?" if len(codes) == 1
               else f"Delete {len(codes)} selected items?")
        if messagebox.askyesno("Confirm Delete", msg + "\nThis cannot be undone."):
            self.db.delete(codes)
            self.refresh()
            self.clear_form()
            messagebox.showinfo("Deleted", "Item(s) deleted successfully.")

    def search(self):
        term = self.search_var.get().strip()
        if not term:
            messagebox.showwarning("Search", "Enter a search term first.")
            return
        rows = self.db.search(term)
        if not rows:
            messagebox.showinfo("No Results", f"No matching item found for '{term}'.")
            return
        self.populate(rows)

    def show_all(self):
        self.search_var.set("")
        self.refresh()

    def on_select(self, _event=None):
        sel = self.tree.selection()
        if len(sel) != 1:
            return
        vals = self.tree.item(sel[0], "values")
        for k, v in zip(COLUMNS, vals):
            self.var[k].set(v)
        self.selected_code = vals[0]
        self.entries["code"].configure(state="disabled")

    def clear_form(self):
        self.entries["code"].configure(state="normal")
        for v in self.var.values():
            v.set("")
        self.selected_code = None
        self.tree.selection_remove(self.tree.selection())


if __name__ == "__main__":
    App().mainloop()
