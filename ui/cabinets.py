"""Écran 3 : Cabinets & Historique Complet (Pleine largeur sans écran scindé)."""

from __future__ import annotations

from tkinter import ttk

import customtkinter as ctk

from database import DatabaseManager
from ui.theme import (
    BG_CARD,
    BG_MAIN,
    BORDER,
    DANGER,
    DANGER_HOVER,
    GRAY,
    INFO,
    PRIMARY,
    PRIMARY_HOVER,
    SUCCESS,
    SUCCESS_HOVER,
    TEXT_DARK,
    TEXT_MUTED,
    ImageViewerModal,
    center_modal,
    confirm_dialog,
    configure_treeview_style,
    create_card,
    is_treeview_cell_click,
    open_single_modal,
    safe_grab,
    show_error,
    show_info,
    show_warning,
)
from utils import (
    FLOOR_OPTIONS,
    UNIT_STATUSES,
    floor_from_label,
    floor_label_fr,
    format_dt,
    month_name_fr,
    parse_float,
    resolve_data_path,
)


class _UnitModal(ctk.CTkToplevel):
    """Popup Ajouter / Modifier un Cabinet ou Local."""

    def __init__(self, parent, db: DatabaseManager, unit: dict | None, on_saved):
        super().__init__(parent)
        self.db = db
        self.unit = unit
        self.on_saved = on_saved
        is_edit = unit is not None

        self.title("Modifier le Cabinet" if is_edit else "Nouveau Cabinet / Local")
        self.configure(fg_color=BG_MAIN)
        center_modal(self, 480, 610)
        safe_grab(self)
        self.bind("<Escape>", lambda _e: self.destroy())

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(side="bottom", fill="x", padx=16, pady=(4, 14))
        ctk.CTkButton(btns, text="Annuler", fg_color=GRAY, width=110, height=40, command=self.destroy).pack(
            side="left"
        )
        ctk.CTkButton(
            btns,
            text="Confirmer",
            fg_color=SUCCESS,
            hover_color=SUCCESS_HOVER,
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._save,
        ).pack(side="right", fill="x", expand=True, padx=(10, 0))

        card = create_card(self)
        card.pack(fill="both", expand=True, padx=16, pady=(16, 6))

        ctk.CTkLabel(
            card,
            text="Modifier le Cabinet" if is_edit else "Nouveau Cabinet / Local",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=PRIMARY,
        ).pack(anchor="w", padx=18, pady=(14, 8))

        self.cab_var = ctk.StringVar(value=unit["cabinet_number"] if is_edit else "")
        floor_labels = [lbl for lbl, _ in FLOOR_OPTIONS]
        initial_floor_lbl = floor_label_fr(int(unit["floor"])) if is_edit else "Rez-de-Chaussée"
        if initial_floor_lbl not in floor_labels:
            initial_floor_lbl = "Rez-de-Chaussée"
        self.floor_var = ctk.StringVar(value=initial_floor_lbl)
        rent_val = float(unit.get("default_rent") or 0.0) if is_edit else 0.0
        self.rent_var = ctk.StringVar(value=f"{rent_val:.3f}" if rent_val > 0 else "")
        due_val = int(unit.get("due_day") or 5) if is_edit else 5
        self.due_day_var = ctk.StringVar(value=f"Le {due_val} du mois")
        self.status_var = ctk.StringVar(value=unit["status"] if is_edit else "Vacant")

        self._add_field(card, "Numéro de Cabinet *", self.cab_var)

        ctk.CTkLabel(card, text="Étage *", font=ctk.CTkFont(size=12, weight="bold")).pack(
            anchor="w", padx=18, pady=(6, 2)
        )
        ctk.CTkOptionMenu(
            card, values=floor_labels, variable=self.floor_var, height=34, fg_color=PRIMARY
        ).pack(fill="x", padx=18, pady=(0, 6))

        self._add_field(card, "Loyer mensuel (DT)", self.rent_var)

        ctk.CTkLabel(
            card, text="Date de paiement", font=ctk.CTkFont(size=12, weight="bold")
        ).pack(anchor="w", padx=18, pady=(6, 2))
        due_options = [f"Le {d} du mois" for d in range(1, 29)]
        ctk.CTkOptionMenu(
            card,
            values=due_options,
            variable=self.due_day_var,
            height=34,
            fg_color=PRIMARY,
        ).pack(fill="x", padx=18, pady=(0, 6))

        ctk.CTkLabel(card, text="Statut", font=ctk.CTkFont(size=12, weight="bold")).pack(
            anchor="w", padx=18, pady=(6, 2)
        )
        status_opts = UNIT_STATUSES if (is_edit and unit.get("status") == "Occupé") else ["Vacant", "Maintenance"]
        ctk.CTkOptionMenu(
            card, values=status_opts, variable=self.status_var, height=34, fg_color=PRIMARY
        ).pack(fill="x", padx=18, pady=(0, 6))

        ctk.CTkLabel(card, text="Notes", font=ctk.CTkFont(size=12, weight="bold")).pack(
            anchor="w", padx=18, pady=(6, 2)
        )
        self.notes_box = ctk.CTkTextbox(card, height=70, border_width=1, border_color=BORDER)
        self.notes_box.pack(fill="both", expand=True, padx=18, pady=(0, 14))
        if is_edit and unit.get("notes"):
            self.notes_box.insert("1.0", unit["notes"])

    def _add_field(self, parent, label: str, var: ctk.StringVar) -> None:
        ctk.CTkLabel(parent, text=label, font=ctk.CTkFont(size=12, weight="bold")).pack(
            anchor="w", padx=18, pady=(6, 2)
        )
        ctk.CTkEntry(parent, textvariable=var, height=34).pack(fill="x", padx=18, pady=(0, 4))

    def _save(self) -> None:
        try:
            cab = self.cab_var.get().strip().upper()
            floor = floor_from_label(self.floor_var.get())
            rent = parse_float(self.rent_var.get(), 0.0)
            due_str = self.due_day_var.get()
            due_day = int("".join(ch for ch in due_str if ch.isdigit()) or "5")
            notes = self.notes_box.get("1.0", "end").strip()
            if self.unit is None:
                self.db.add_unit(
                    cab, floor, "", 0.0, self.status_var.get(), notes, default_rent=rent, due_day=due_day
                )
            else:
                self.db.update_unit(
                    self.unit["cabinet_number"],
                    cab,
                    floor,
                    self.unit.get("category", ""),
                    float(self.unit.get("surface_area") or 0.0),
                    self.status_var.get(),
                    notes,
                    default_rent=rent,
                    due_day=due_day,
                )
            self.on_saved(cab)
            self.destroy()
        except Exception as exc:
            show_error("Erreur", str(exc))


class CabinetsScreen(ctk.CTkFrame):
    """Écran pleine largeur des cabinets avec bascule vers l'historique complet."""

    def __init__(self, parent, db: DatabaseManager):
        super().__init__(parent, fg_color=BG_MAIN)
        self.db = db
        configure_treeview_style()
        self.selected_cabinet: str | None = None
        self._search_after_id: str | None = None
        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._schedule_search())

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._build_list_view()
        self._build_history_view()
        self._show_list_view()
        self.refresh()

    def _build_list_view(self) -> None:
        self.list_frame = ctk.CTkFrame(self, fg_color=BG_MAIN)
        self.list_frame.grid(row=0, column=0, sticky="nsew")

        # Barre d'actions + recherche (sans encadré de titre)
        header = create_card(self.list_frame)
        header.pack(fill="x", padx=20, pady=(16, 10))

        btn_row = ctk.CTkFrame(header, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=12)

        ctk.CTkButton(
            btn_row,
            text="+ Nouveau Cabinet",
            fg_color=SUCCESS,
            hover_color=SUCCESS_HOVER,
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._add_unit,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            btn_row,
            text="Voir Historique Complet",
            fg_color=PRIMARY,
            hover_color=PRIMARY_HOVER,
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._open_selected_history,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            btn_row,
            text="Modifier",
            fg_color=INFO,
            hover_color=PRIMARY_HOVER,
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._edit_unit,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            btn_row,
            text="Supprimer",
            fg_color=DANGER,
            hover_color=DANGER_HOVER,
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._delete_unit,
        ).pack(side="left")

        self.search_entry = ctk.CTkEntry(
            btn_row,
            textvariable=self.search_var,
            placeholder_text="Rechercher (N°, locataire)...",
            width=250,
            height=36,
        )
        self.search_entry.pack(side="right")

        # Tableau pleine largeur
        t_card = create_card(self.list_frame)
        t_card.pack(fill="both", expand=True, padx=20, pady=(0, 16))

        cols = ("cabinet", "floor", "tenant", "rent", "due_day", "status", "notes")
        self.unit_tree = ttk.Treeview(
            t_card, columns=cols, show="headings", style="Immo.Treeview", selectmode="browse"
        )
        for cid, title, w in [
            ("cabinet", "N° Cabinet", 110),
            ("floor", "Étage", 130),
            ("tenant", "Locataire Actuel", 210),
            ("rent", "Loyer (DT)", 120),
            ("due_day", "Date de paiement", 130),
            ("status", "Statut", 95),
            ("notes", "Notes", 210),
        ]:
            self.unit_tree.heading(cid, text=title)
            anchor = "e" if cid == "rent" else "w"
            self.unit_tree.column(cid, width=w, minwidth=65, anchor=anchor)

        vsb = ttk.Scrollbar(t_card, orient="vertical", command=self.unit_tree.yview)
        xsb = ttk.Scrollbar(t_card, orient="horizontal", command=self.unit_tree.xview)
        self.unit_tree.configure(yscrollcommand=vsb.set, xscrollcommand=xsb.set)
        xsb.pack(side="bottom", fill="x", padx=12, pady=(0, 8))
        self.unit_tree.pack(side="left", fill="both", expand=True, padx=(12, 0), pady=(12, 0))
        vsb.pack(side="right", fill="y", padx=(0, 8), pady=(12, 0))

        self.unit_tree.bind("<<TreeviewSelect>>", self._on_unit_selected)
        self.unit_tree.bind("<Double-1>", lambda e: self._open_selected_history() if is_treeview_cell_click(self.unit_tree, e) else None)

    def _build_history_view(self) -> None:
        self.history_frame = ctk.CTkFrame(self, fg_color=BG_MAIN)
        self.history_frame.grid(row=0, column=0, sticky="nsew")

        top = create_card(self.history_frame)
        top.pack(fill="x", padx=20, pady=(16, 10))

        ctk.CTkButton(
            top,
            text="Retour aux Cabinets",
            fg_color=GRAY,
            hover_color="#475569",
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._show_list_view,
        ).pack(side="left", padx=16, pady=12)

        self.hist_title = ctk.CTkLabel(
            top,
            text="Historique Complet du Cabinet",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=PRIMARY,
        )
        self.hist_title.pack(side="left", padx=8, pady=12)

        # Résumé financier du cabinet
        sum_box = create_card(self.history_frame)
        sum_box.pack(fill="x", padx=20, pady=(0, 10))
        for i in range(3):
            sum_box.grid_columnconfigure(i, weight=1)

        self.sum_collected = self._make_stat(sum_box, 0, "Total Encaissé (Historique)", "0.000 DT", SUCCESS)
        self.sum_unpaid = self._make_stat(sum_box, 1, "Total Impayés", "0.000 DT", DANGER)
        self.sum_tenants = self._make_stat(sum_box, 2, "Locataires Successifs", "0", PRIMARY)

        # Onglets pleine largeur
        tabs_card = create_card(self.history_frame)
        tabs_card.pack(fill="both", expand=True, padx=20, pady=(0, 16))

        self.tabs = ctk.CTkTabview(tabs_card, fg_color=BG_CARD)
        self.tabs.pack(fill="both", expand=True, padx=12, pady=10)

        t_pay = self.tabs.add("Paiements")
        t_leases = self.tabs.add("Locataires")

        pay_wrap = ctk.CTkFrame(t_pay, fg_color="transparent")
        pay_wrap.pack(fill="both", expand=True, padx=6, pady=(6, 8))
        self.pay_tree = ttk.Treeview(
            pay_wrap,
            columns=("period", "tenant", "expected", "paid", "status", "method", "notes"),
            show="headings",
            style="Immo.Treeview",
        )
        for cid, title, w in [
            ("period", "Période", 120),
            ("tenant", "Locataire", 190),
            ("expected", "Loyer (DT)", 115),
            ("paid", "Payé (DT)", 115),
            ("status", "Statut", 95),
            ("method", "Mode", 90),
            ("notes", "Moulahadhat", 220),
        ]:
            self.pay_tree.heading(cid, text=title)
            self.pay_tree.column(cid, width=w, minwidth=70)
        p_vsb = ttk.Scrollbar(pay_wrap, orient="vertical", command=self.pay_tree.yview)
        p_xsb = ttk.Scrollbar(pay_wrap, orient="horizontal", command=self.pay_tree.xview)
        self.pay_tree.configure(yscrollcommand=p_vsb.set, xscrollcommand=p_xsb.set)
        self.pay_tree.tag_configure("Payé", background="#F0FDF4")
        self.pay_tree.tag_configure("Partiel", background="#FFF7ED")
        self.pay_tree.tag_configure("En Retard", background="#FEF2F2")
        self.pay_tree.tag_configure("Impayé", background="#EFF6FF")
        p_xsb.pack(side="bottom", fill="x")
        self.pay_tree.pack(side="left", fill="both", expand=True)
        p_vsb.pack(side="right", fill="y")
        self.pay_tree.bind("<Double-1>", lambda e: self._view_selected_payment_photo() if is_treeview_cell_click(self.pay_tree, e) else None)

        ctk.CTkButton(
            t_pay,
            text="Voir Preuve Photo du Paiement Sélectionné",
            fg_color=INFO,
            hover_color=PRIMARY_HOVER,
            height=36,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._view_selected_payment_photo,
        ).pack(anchor="w", padx=6, pady=(0, 6))

        lease_wrap = ctk.CTkFrame(t_leases, fg_color="transparent")
        lease_wrap.pack(fill="both", expand=True, padx=6, pady=6)
        self.lease_tree = ttk.Treeview(
            lease_wrap,
            columns=("tenant", "rent", "state", "notes"),
            show="headings",
            style="Immo.Treeview",
        )
        for cid, title, w in [
            ("tenant", "Locataire", 250),
            ("rent", "Loyer (DT)", 140),
            ("state", "État", 110),
            ("notes", "Moulahadhat", 320),
        ]:
            self.lease_tree.heading(cid, text=title)
            self.lease_tree.column(cid, width=w, minwidth=70)
        l_vsb = ttk.Scrollbar(lease_wrap, orient="vertical", command=self.lease_tree.yview)
        l_xsb = ttk.Scrollbar(lease_wrap, orient="horizontal", command=self.lease_tree.xview)
        self.lease_tree.configure(yscrollcommand=l_vsb.set, xscrollcommand=l_xsb.set)
        l_xsb.pack(side="bottom", fill="x")
        self.lease_tree.pack(side="left", fill="both", expand=True)
        l_vsb.pack(side="right", fill="y")

    def _make_stat(self, parent, col: int, title: str, val: str, color: str) -> ctk.CTkLabel:
        f = ctk.CTkFrame(parent, fg_color="transparent")
        f.grid(row=0, column=col, sticky="ew", padx=16, pady=12)
        ctk.CTkLabel(f, text=title, font=ctk.CTkFont(size=11, weight="bold"), text_color=TEXT_MUTED).pack(
            anchor="w"
        )
        lbl = ctk.CTkLabel(f, text=val, font=ctk.CTkFont(size=17, weight="bold"), text_color=color)
        lbl.pack(anchor="w")
        return lbl

    def _show_list_view(self) -> None:
        self.history_frame.grid_forget()
        self.list_frame.grid(row=0, column=0, sticky="nsew")

    def _show_history_view(self) -> None:
        self.list_frame.grid_forget()
        self.history_frame.grid(row=0, column=0, sticky="nsew")

    def select_cabinet(self, cabinet_number: str) -> None:
        self.selected_cabinet = cabinet_number
        self.refresh_units()
        if self.unit_tree.exists(cabinet_number):
            self.unit_tree.selection_set(cabinet_number)
            self.unit_tree.see(cabinet_number)
        if not self._load_history(cabinet_number):
            self._show_list_view()
            return
        self._show_history_view()

    def refresh(self) -> None:
        self._show_list_view()
        self.refresh_units()
        if self.selected_cabinet:
            self._load_history(self.selected_cabinet)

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
            self._search_after_id = self.after(180, self.refresh_units)
        else:
            self.refresh_units()

    def refresh_units(self) -> None:
        for item in self.unit_tree.get_children():
            self.unit_tree.delete(item)
        units = self.db.get_units_overview(self.search_var.get())
        for u in units:
            rent_disp = format_dt(u["current_rent"]) if float(u.get("current_rent") or 0) > 0 else "-"
            self.unit_tree.insert(
                "",
                "end",
                iid=u["cabinet_number"],
                values=(
                    u["cabinet_number"],
                    floor_label_fr(int(u["floor"])),
                    u.get("current_tenant") or "Vacant",
                    rent_disp,
                    f"Le {int(u.get('due_day') or 5)} du mois",
                    u["status"],
                    (u.get("notes") or "").replace("\n", " "),
                ),
            )
        if self.selected_cabinet and self.unit_tree.exists(self.selected_cabinet):
            self.unit_tree.selection_set(self.selected_cabinet)
        else:
            self.selected_cabinet = None

    def _on_unit_selected(self, _event=None) -> None:
        sel = self.unit_tree.selection()
        if sel:
            self.selected_cabinet = sel[0]

    def _open_selected_history(self) -> None:
        if not self.selected_cabinet:
            show_warning("Sélection requise", "Sélectionnez d'abord un cabinet dans la liste.")
            return
        self._load_history(self.selected_cabinet)
        self._show_history_view()

    def _load_history(self, cabinet_number: str) -> bool:
        hist = self.db.get_cabinet_history(cabinet_number)
        if not hist:
            return False
        u = hist["unit"]
        self.hist_title.configure(
            text=f"Historique Complet - {u['cabinet_number']} ({floor_label_fr(int(u['floor']))})"
        )
        self.sum_collected.configure(text=format_dt(hist["collected_total"]))
        self.sum_unpaid.configure(text=format_dt(hist["unpaid_total"]))
        self.sum_tenants.configure(text=str(hist["tenant_count"]))

        for t in (self.pay_tree, self.lease_tree):
            for item in t.get_children():
                t.delete(item)

        for p in hist["payments"]:
            self.pay_tree.insert(
                "",
                "end",
                iid=str(p["id"]),
                values=(
                    f"{month_name_fr(p['period_month'])} {p['period_year']}",
                    p.get("business_name") or p.get("full_name") or "",
                    format_dt(p["amount_expected"]),
                    format_dt(p["amount_paid"]),
                    p["status"],
                    p.get("payment_method") or "-",
                    (p.get("moulahadhat") or "").replace("\n", " "),
                ),
                tags=(p["status"],),
            )

        for l in hist["leases"]:
            self.lease_tree.insert(
                "",
                "end",
                values=(
                    l.get("business_name") or l.get("full_name") or "",
                    format_dt(l["monthly_rent"]),
                    "Actif" if l["is_active"] else "Clôturé",
                    (l.get("moulahadhat") or "").replace("\n", " "),
                ),
            )
        return True

    def _view_selected_payment_photo(self) -> None:
        try:
            sel = self.pay_tree.selection()
            if not sel:
                show_warning("Sélection requise", "Sélectionnez un paiement dans l'onglet Paiements.")
                return
            p = self.db.get_payment_by_id(int(sel[0]))
            if not p or not (p.get("proof_photo_path") or "").strip():
                show_info("Aucune photo", "Aucune photo preuve n'est attachée à ce paiement.")
                return
            open_single_modal(
                self,
                "_active_image_modal",
                lambda: ImageViewerModal(
                    self,
                    resolve_data_path(p["proof_photo_path"], self.db.data_dir),
                    title=f"Preuve — {p['cabinet_number']}",
                ),
            )
        except Exception as exc:
            show_error("Erreur", str(exc))

    def _add_unit(self) -> None:
        open_single_modal(
            self,
            "_active_unit_modal",
            lambda: _UnitModal(self, self.db, None, on_saved=lambda cab: self._after_unit_saved(cab)),
        )

    def _edit_unit(self) -> None:
        if not self.selected_cabinet:
            show_warning("Sélection requise", "Sélectionnez un cabinet à modifier.")
            return
        unit = self.db.get_unit_by_number(self.selected_cabinet)
        if unit:
            open_single_modal(
                self,
                "_active_unit_modal",
                lambda: _UnitModal(self, self.db, unit, on_saved=lambda cab: self._after_unit_saved(cab)),
            )

    def _after_unit_saved(self, cab: str) -> None:
        self.selected_cabinet = cab
        self.refresh_units()

    def _delete_unit(self) -> None:
        if not self.selected_cabinet:
            show_warning("Sélection requise", "Sélectionnez un cabinet à supprimer.")
            return
        if not confirm_dialog(
            "Confirmation de suppression",
            f"Voulez-vous vraiment supprimer le cabinet {self.selected_cabinet} ?",
        ):
            return
        try:
            self.db.delete_unit(self.selected_cabinet)
            self.selected_cabinet = None
            self.refresh_units()
            show_info("Supprimé", "Le cabinet a été supprimé.")
        except Exception as exc:
            show_error("Suppression impossible", str(exc))
