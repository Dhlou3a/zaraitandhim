"""Écran 5 : Documents (Filtrage par date et recherche par cabinet ou locataire)."""

from __future__ import annotations

from datetime import date
from tkinter import ttk

import customtkinter as ctk

from database import DatabaseManager
from ui.theme import (
    BG_MAIN,
    GRAY,
    PRIMARY,
    PRIMARY_HOVER,
    CalendarModal,
    configure_treeview_style,
    create_card,
    is_treeview_cell_click,
    open_single_modal,
    show_error,
)
from utils import month_name_fr, open_file_in_os, resolve_data_path


class SettingsScreen(ctk.CTkFrame):
    """Écran Documents pleine largeur avec filtre par date et recherche Cabinet/Locataire."""

    def __init__(self, parent, db: DatabaseManager, on_settings_saved=None):
        super().__init__(parent, fg_color=BG_MAIN)
        self.db = db
        self.on_settings_saved = on_settings_saved
        configure_treeview_style()

        self.selected_date: str | None = None
        self._search_after_id: str | None = None
        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._schedule_search())

        self._build_layout()
        self.refresh()

    def _build_layout(self) -> None:
        # Barre de filtres (Date + Recherche Cabinet/Locataire)
        f_card = create_card(self)
        f_card.pack(fill="x", padx=20, pady=(16, 10))

        bar = ctk.CTkFrame(f_card, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=10)

        ctk.CTkLabel(bar, text="Date :", font=ctk.CTkFont(size=12, weight="bold")).pack(
            side="left", padx=(0, 6)
        )
        self.date_btn = ctk.CTkButton(
            bar,
            text=self._date_btn_label(),
            fg_color=PRIMARY,
            hover_color=PRIMARY_HOVER,
            height=36,
            width=190,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._open_calendar,
        )
        self.date_btn.pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            bar,
            text="Toutes les dates",
            fg_color=GRAY,
            hover_color="#475569",
            height=36,
            width=130,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._clear_date,
        ).pack(side="left", padx=(0, 14))

        self.search_entry = ctk.CTkEntry(
            bar,
            textvariable=self.search_var,
            placeholder_text="Rechercher par Cabinet ou Locataire...",
            height=36,
        )
        self.search_entry.pack(side="left", fill="x", expand=True)

        # Tableau pleine largeur
        docs_frame = create_card(self)
        docs_frame.pack(fill="both", expand=True, padx=20, pady=(0, 16))

        self.doc_tree = ttk.Treeview(
            docs_frame,
            columns=("title", "cabinet", "tenant", "date"),
            show="headings",
            style="Immo.Treeview",
            selectmode="browse",
        )
        for cid, title, w in [
            ("title", "Titre du Document", 320),
            ("cabinet", "Cabinet", 150),
            ("tenant", "Locataire", 240),
            ("date", "Ajouté le", 170),
        ]:
            self.doc_tree.heading(cid, text=title)
            self.doc_tree.column(cid, width=w, minwidth=70)

        vsb = ttk.Scrollbar(docs_frame, orient="vertical", command=self.doc_tree.yview)
        xsb = ttk.Scrollbar(docs_frame, orient="horizontal", command=self.doc_tree.xview)
        self.doc_tree.configure(yscrollcommand=vsb.set, xscrollcommand=xsb.set)
        xsb.pack(side="bottom", fill="x", padx=14, pady=(0, 8))
        self.doc_tree.pack(side="left", fill="both", expand=True, padx=(14, 0), pady=(14, 0))
        vsb.pack(side="right", fill="y", padx=(0, 8), pady=(14, 0))
        self.doc_tree.bind("<Double-1>", lambda e: self._open_on_double_click() if is_treeview_cell_click(self.doc_tree, e) else None)

    def _date_btn_label(self) -> str:
        if self.selected_date:
            parts = self.selected_date.split("-")
            return f"{int(parts[2]):02d} {month_name_fr(int(parts[1]))} {parts[0]}"
        return "Toutes les dates"

    def _open_calendar(self) -> None:
        if self.selected_date:
            p = [int(x) for x in self.selected_date.split("-")]
            init_d = date(p[0], p[1], p[2])
        else:
            init_d = date.today()
        open_single_modal(
            self,
            "_active_cal_modal",
            lambda: CalendarModal(self, initial_date=init_d, on_select=self._on_date_picked, allow_all=False),
        )

    def _on_date_picked(self, picked: date | None) -> None:
        if picked:
            self.selected_date = picked.isoformat()
            self.date_btn.configure(text=self._date_btn_label())
            self.refresh()

    def _clear_date(self) -> None:
        self.selected_date = None
        self.date_btn.configure(text=self._date_btn_label())
        self.refresh()

    def _schedule_search(self) -> None:
        if self._search_after_id is not None:
            try:
                self.after_cancel(self._search_after_id)
            except Exception:
                pass
            self._search_after_id = None
        try:
            focus_w = self.focus_get()
        except Exception:
            focus_w = None
        if focus_w is not None and hasattr(self, "search_entry") and str(focus_w).startswith(str(self.search_entry)):
            self._search_after_id = self.after(180, self.refresh)
        else:
            self.refresh()

    def refresh(self) -> None:
        for item in self.doc_tree.get_children():
            self.doc_tree.delete(item)
        for d in self.db.get_documents(search=self.search_var.get(), exact_date=self.selected_date):
            self.doc_tree.insert(
                "",
                "end",
                iid=str(d["id"]),
                values=(
                    d["title"],
                    d.get("cabinet_number") or "-",
                    d.get("tenant_name") or "-",
                    d["uploaded_at"],
                ),
            )

    def _open_on_double_click(self) -> None:
        try:
            sel = self.doc_tree.selection()
            if not sel:
                return
            doc_id = int(sel[0])
            doc = self.db.get_document_by_id(doc_id)
            if not doc:
                return
            full_path = resolve_data_path(doc["file_path"], self.db.data_dir)
            if not full_path.exists():
                show_error("Introuvable", "Le fichier n'existe plus sur le disque.")
                return
            open_file_in_os(full_path)
        except Exception as exc:
            show_error("Erreur", str(exc))
