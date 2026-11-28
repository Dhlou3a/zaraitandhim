"""Écran 2 : Loyers (Encaissements, Preuves Photo et Quittances PDF)."""

from __future__ import annotations

from datetime import date, datetime
from tkinter import ttk

import customtkinter as ctk

from database import DatabaseManager
from pdf_generator import generate_quittance_pdf
from ui.payment_modal import PaymentModal
from ui.theme import (
    BG_MAIN,
    INFO,
    PRIMARY,
    PRIMARY_HOVER,
    SUCCESS,
    SUCCESS_HOVER,
    TEXT_MUTED,
    CalendarModal,
    ImageViewerModal,
    configure_treeview_style,
    create_card,
    is_treeview_cell_click,
    open_single_modal,
    show_error,
    show_info,
    show_warning,
)
from utils import (
    format_dt,
    month_name_fr,
    open_file_in_os,
    resolve_data_path,
    sanitize_filename,
)


class PaymentsScreen(ctk.CTkFrame):
    """Écran de gestion des paiements mensuels, preuves et quittances."""

    def __init__(self, parent, db: DatabaseManager):
        super().__init__(parent, fg_color=BG_MAIN)
        self.db = db
        configure_treeview_style()

        today = date.today()
        self.selected_month: int | None = today.month
        self.selected_year: int | None = today.year
        self.selected_date: str | None = None
        self._search_after_id: str | None = None
        self.status_var = ctk.StringVar(value="Tous")
        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._schedule_search())

        self._build_filters()
        self._build_table()
        self._build_actions()

        self.refresh()

    def _build_filters(self) -> None:
        f_card = create_card(self)
        f_card.pack(fill="x", padx=20, pady=(16, 10))

        inner = ctk.CTkFrame(f_card, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=10)

        ctk.CTkLabel(inner, text="Période :", font=ctk.CTkFont(size=12, weight="bold")).pack(
            side="left", padx=(0, 6)
        )
        self.period_btn = ctk.CTkButton(
            inner,
            text=self._period_btn_label(),
            fg_color=PRIMARY,
            hover_color=PRIMARY_HOVER,
            height=34,
            width=190,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._open_period_calendar,
        )
        self.period_btn.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(inner, text="Statut :", font=ctk.CTkFont(size=12, weight="bold")).pack(
            side="left", padx=(0, 6)
        )
        ctk.CTkOptionMenu(
            inner,
            values=["Tous", "Payé", "Partiel", "Impayé", "En Retard"],
            variable=self.status_var,
            width=125,
            height=34,
            fg_color=PRIMARY,
            button_color=PRIMARY_HOVER,
            command=lambda _: self.refresh(),
        ).pack(side="left", padx=(0, 12))

        self.search_entry = ctk.CTkEntry(
            inner,
            textvariable=self.search_var,
            placeholder_text="Rechercher N° Cabinet ou Locataire...",
            height=34,
            width=210,
        )
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))

        ctk.CTkButton(
            inner,
            text="Générer ce mois",
            fg_color=SUCCESS,
            hover_color=SUCCESS_HOVER,
            height=34,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._generate_selected_month,
        ).pack(side="right")

    def _build_table(self) -> None:
        t_card = create_card(self)
        t_card.pack(fill="both", expand=True, padx=20, pady=(0, 10))

        cols = (
            "cabinet",
            "tenant",
            "period",
            "expected",
            "paid",
            "remaining",
            "status",
            "method",
            "photo",
            "notes",
        )
        self.tree = ttk.Treeview(
            t_card,
            columns=cols,
            show="headings",
            style="Immo.Treeview",
            selectmode="browse",
        )
        headers = [
            ("cabinet", "N° Cabinet", 80),
            ("tenant", "Locataire", 155),
            ("period", "Période", 100),
            ("expected", "Attendu (DT)", 95),
            ("paid", "Payé (DT)", 95),
            ("remaining", "Reste (DT)", 95),
            ("status", "Statut", 85),
            ("method", "Mode", 75),
            ("photo", "Photo", 65),
            ("notes", "Moulahadhat", 145),
        ]
        for col_id, title, width in headers:
            self.tree.heading(col_id, text=title)
            anchor = "e" if col_id in ("expected", "paid", "remaining") else "w"
            self.tree.column(col_id, width=width, minwidth=55, anchor=anchor)

        self.tree.tag_configure("Payé", background="#F0FDF4")
        self.tree.tag_configure("Partiel", background="#FFF7ED")
        self.tree.tag_configure("En Retard", background="#FEF2F2")
        self.tree.tag_configure("Impayé", background="#EFF6FF")

        vsb = ttk.Scrollbar(t_card, orient="vertical", command=self.tree.yview)
        xsb = ttk.Scrollbar(t_card, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=xsb.set)
        xsb.pack(side="bottom", fill="x", padx=10, pady=(0, 8))
        self.tree.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=(10, 0))
        vsb.pack(side="right", fill="y", padx=(0, 6), pady=(10, 0))

        self.tree.bind("<Double-1>", lambda e: self._open_payment_modal() if is_treeview_cell_click(self.tree, e) else None)

    def _build_actions(self) -> None:
        bar = create_card(self)
        bar.pack(fill="x", padx=20, pady=(0, 16))

        inner = ctk.CTkFrame(bar, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=12)

        ctk.CTkButton(
            inner,
            text="Encaisser / Modifier Paiement",
            fg_color=SUCCESS,
            hover_color=SUCCESS_HOVER,
            height=40,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._open_payment_modal,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            inner,
            text="Voir Preuve Photo",
            fg_color=INFO,
            hover_color=PRIMARY_HOVER,
            height=40,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._view_photo,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            inner,
            text="Imprimer Quittance (PDF)",
            fg_color=PRIMARY,
            hover_color=PRIMARY_HOVER,
            height=40,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._print_quittance,
        ).pack(side="left")

        self.count_lbl = ctk.CTkLabel(
            inner,
            text="0 ligne(s)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=TEXT_MUTED,
        )
        self.count_lbl.pack(side="right")

    def _selected_payment_id(self) -> int | None:
        sel = self.tree.selection()
        if not sel:
            return None
        return int(sel[0])

    def _period_btn_label(self) -> str:
        if self.selected_date:
            parts = self.selected_date.split("-")
            return f"{int(parts[2]):02d} {month_name_fr(int(parts[1]))} {parts[0]}"
        if self.selected_month and self.selected_year:
            return f"{month_name_fr(self.selected_month)} {self.selected_year}"
        return "Toutes les périodes"

    def _open_period_calendar(self) -> None:
        if self.selected_date:
            p = [int(x) for x in self.selected_date.split("-")]
            init_d = date(p[0], p[1], p[2])
        else:
            init_d = date(self.selected_year or date.today().year, self.selected_month or date.today().month, 1)
        open_single_modal(
            self,
            "_active_cal_modal",
            lambda: CalendarModal(self, initial_date=init_d, on_select=self._on_period_picked, allow_all=True),
        )

    def _on_period_picked(self, result: tuple) -> None:
        kind, val = result
        if kind == "day":
            self.selected_date = val.isoformat()
            self.selected_month = val.month
            self.selected_year = val.year
        elif kind == "month":
            self.selected_date = None
            self.selected_year, self.selected_month = val
        else:
            self.selected_date = None
            self.selected_month = None
            self.selected_year = None
        self.period_btn.configure(text=self._period_btn_label())
        self.refresh()

    def _generate_selected_month(self) -> None:
        month = self.selected_month or date.today().month
        year = self.selected_year or date.today().year
        created = self.db.generate_monthly_rents(month, year)
        self.selected_date = None
        self.selected_month = month
        self.selected_year = year
        self.period_btn.configure(text=self._period_btn_label())
        show_info(
            "Génération terminée",
            f"{created} échéance(s) créée(s) pour {month_name_fr(month)} {year}.",
        )
        self.refresh()

    def _open_payment_modal(self) -> None:
        pid = self._selected_payment_id()
        if pid is None:
            show_warning("Sélection requise", "Veuillez sélectionner une ligne de loyer dans le tableau.")
            return
        open_single_modal(
            self,
            "_active_payment_modal",
            lambda: PaymentModal(self, self.db, pid, on_saved=self.refresh),
        )

    def _view_photo(self) -> None:
        try:
            pid = self._selected_payment_id()
            if pid is None:
                show_warning("Sélection requise", "Veuillez sélectionner un paiement dans le tableau.")
                return
            p = self.db.get_payment_by_id(pid)
            if not p or not (p.get("proof_photo_path") or "").strip():
                show_info("Aucune photo", "Aucune photo preuve de paiement n'est jointe à cette ligne.")
                return
            full_path = resolve_data_path(p["proof_photo_path"], self.db.data_dir)
            open_single_modal(
                self,
                "_active_image_modal",
                lambda: ImageViewerModal(
                    self,
                    full_path,
                    title=f"Preuve - {p['cabinet_number']} ({month_name_fr(p['period_month'])} {p['period_year']})",
                ),
            )
        except Exception as exc:
            show_error("Erreur", str(exc))

    def _print_quittance(self) -> None:
        pid = self._selected_payment_id()
        if pid is None:
            show_warning("Sélection requise", "Veuillez sélectionner un paiement pour générer la quittance.")
            return
        p = self.db.get_payment_by_id(pid)
        if not p:
            return
        if float(p.get("amount_paid") or 0.0) <= 0.0005:
            show_warning(
                "Aucun montant encaissé",
                "Impossible d'imprimer une quittance pour un loyer impayé (0.000 DT).",
            )
            return
        settings = self.db.get_building_settings()
        safe_cab = sanitize_filename(p["cabinet_number"])
        filename = f"Quittance_{safe_cab}_{p['period_year']}-{p['period_month']:02d}.pdf"
        out_path = self.db.data_dir / "exports" / filename
        try:
            try:
                generate_quittance_pdf(p, settings, out_path)
            except PermissionError:
                ts = datetime.now().strftime("%H%M%S")
                alt_name = f"Quittance_{safe_cab}_{p['period_year']}-{p['period_month']:02d}_{ts}.pdf"
                out_path = self.db.data_dir / "exports" / alt_name
                generate_quittance_pdf(p, settings, out_path)
            open_file_in_os(out_path)
        except Exception as exc:
            show_error("Erreur PDF", f"Impossible de générer la quittance : {exc}")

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
        prev_sel = self.tree.selection()
        for item in self.tree.get_children():
            self.tree.delete(item)

        is_all = self.selected_month is None and self.selected_year is None and not self.selected_date
        rows = self.db.get_payments(
            month=self.selected_month,
            year=self.selected_year,
            status=self.status_var.get(),
            search=self.search_var.get(),
            exact_date=self.selected_date,
        )
        tot_exp = 0.0
        tot_col = 0.0
        tot_rem = 0.0
        display_limit = 1000 if is_all else len(rows)
        for idx, r in enumerate(rows):
            exp = float(r["amount_expected"])
            paid = float(r["amount_paid"])
            rem = max(0.0, round(exp - paid, 3))
            tot_exp += exp
            tot_col += paid
            tot_rem += rem
            if idx >= display_limit:
                continue
            tenant_disp = r.get("business_name") or r.get("full_name") or ""
            period_disp = f"{month_name_fr(r['period_month'])} {r['period_year']}"
            has_photo = "Oui" if (r.get("proof_photo_path") or "").strip() else "-"
            notes_disp = (r.get("moulahadhat") or "").replace("\n", " ")
            if len(notes_disp) > 40:
                notes_disp = notes_disp[:37] + "..."

            self.tree.insert(
                "",
                "end",
                iid=str(r["id"]),
                values=(
                    r["cabinet_number"],
                    tenant_disp,
                    period_disp,
                    format_dt(exp),
                    format_dt(paid),
                    format_dt(rem),
                    r["status"],
                    r.get("payment_method") or "-",
                    has_photo,
                    notes_disp,
                ),
                tags=(r["status"],),
            )
        suffix = f" ({display_limit} affichées)" if is_all and len(rows) > display_limit else ""
        self.count_lbl.configure(
            text=f"{len(rows)} ligne(s){suffix}  |  Attendu : {format_dt(tot_exp)}  |  Payé : {format_dt(tot_col)}  |  Reste : {format_dt(tot_rem)}"
        )
        if prev_sel and self.tree.exists(prev_sel[0]):
            self.tree.selection_set(prev_sel[0])
