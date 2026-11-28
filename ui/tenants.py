"""Écran 4 : Locataires & Moulahadhat (Pleine largeur, sans Contrats de Bail)."""

from __future__ import annotations

from datetime import date, timedelta
from tkinter import ttk

import customtkinter as ctk

from database import DatabaseManager
from ui.theme import (
    BG_MAIN,
    BORDER,
    DANGER,
    DANGER_HOVER,
    GRAY,
    PRIMARY,
    PRIMARY_HOVER,
    SUCCESS,
    SUCCESS_HOVER,
    WARNING,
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
from utils import parse_float


class _TenantModal(ctk.CTkToplevel):
    """Popup Ajouter / Modifier un Locataire avec sélection directe du Cabinet."""

    def __init__(self, parent, db: DatabaseManager, tenant: dict | None, on_saved):
        super().__init__(parent)
        self.db = db
        self.tenant = tenant
        self.on_saved = on_saved
        is_edit = tenant is not None

        self.title("Modifier le Locataire" if is_edit else "Nouveau Locataire")
        self.configure(fg_color=BG_MAIN)
        center_modal(self, 500, 600)
        safe_grab(self)
        self.bind("<Escape>", lambda _e: self.destroy())

        # Boutons épinglés en bas de la fenêtre AVANT le contenu pour être toujours visibles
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
            text="Modifier le Locataire" if is_edit else "Nouveau Locataire",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=PRIMARY,
        ).pack(anchor="w", padx=18, pady=(14, 8))

        self.name_var = ctk.StringVar(value=tenant["full_name"] if is_edit else "")
        self.phone_var = ctk.StringVar(value=tenant["phone"] if is_edit else "")
        self.cin_var = ctk.StringVar(value=tenant["cin_number"] if is_edit else "")

        ctk.CTkLabel(card, text="Nom complet *", font=ctk.CTkFont(size=12, weight="bold")).pack(
            anchor="w", padx=18, pady=(4, 2)
        )
        ctk.CTkEntry(card, textvariable=self.name_var, height=34).pack(fill="x", padx=18, pady=(0, 4))

        self.vacant_units = self.db.get_vacant_units()
        self._unit_rents = {u["cabinet_number"]: float(u.get("default_rent") or 0.0) for u in self.vacant_units}
        self._unit_due_days = {u["cabinet_number"]: int(u.get("due_day") or 5) for u in self.vacant_units}
        current_cab = (tenant.get("active_cabinet") or "").strip() if is_edit else ""

        self.cab_var = ctk.StringVar(value="Aucun")
        self.rent_var = ctk.StringVar(value="")

        if not current_cab:
            cab_options = ["Aucun"] + [u["cabinet_number"] for u in self.vacant_units]
            ctk.CTkLabel(card, text="Cabinet à louer", font=ctk.CTkFont(size=12, weight="bold")).pack(
                anchor="w", padx=18, pady=(4, 2)
            )
            ctk.CTkOptionMenu(
                card,
                values=cab_options,
                variable=self.cab_var,
                height=34,
                fg_color=PRIMARY,
                command=self._on_cab_selected,
            ).pack(fill="x", padx=18, pady=(0, 4))

            self.rent_holder = ctk.CTkFrame(card, fg_color="transparent")
            self.rent_holder.pack(fill="x", padx=18, pady=0)
            self.rent_lbl = ctk.CTkLabel(
                self.rent_holder, text="Loyer mensuel (DT)", font=ctk.CTkFont(size=12, weight="bold")
            )
            self.rent_entry = ctk.CTkEntry(self.rent_holder, textvariable=self.rent_var, height=34)
        else:
            ctk.CTkLabel(
                card,
                text=f"Cabinet actuel : {current_cab}",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=SUCCESS,
            ).pack(anchor="w", padx=18, pady=(6, 4))

        for lbl, var in [
            ("Téléphone", self.phone_var),
            ("N° CIN", self.cin_var),
        ]:
            ctk.CTkLabel(card, text=lbl, font=ctk.CTkFont(size=12, weight="bold")).pack(
                anchor="w", padx=18, pady=(4, 2)
            )
            ctk.CTkEntry(card, textvariable=var, height=34).pack(fill="x", padx=18, pady=(0, 4))

        ctk.CTkLabel(
            card,
            text="Moulahadhat",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=PRIMARY,
        ).pack(anchor="w", padx=18, pady=(6, 2))
        self.notes_box = ctk.CTkTextbox(card, height=84, border_width=1, border_color=BORDER)
        self.notes_box.pack(fill="both", expand=True, padx=18, pady=(0, 14))
        if is_edit and tenant.get("moulahadhat"):
            self.notes_box.insert("1.0", tenant["moulahadhat"])

    def _on_cab_selected(self, cab_choice: str) -> None:
        if cab_choice == "Aucun":
            self.rent_lbl.pack_forget()
            self.rent_entry.pack_forget()
            self.rent_var.set("")
        else:
            r = self._unit_rents.get(cab_choice, 0.0)
            self.rent_var.set(f"{r:.3f}" if r > 0 else "")
            self.rent_lbl.pack(anchor="w", pady=(4, 2))
            self.rent_entry.pack(fill="x", pady=(0, 4))

    def _save(self) -> None:
        try:
            notes = self.notes_box.get("1.0", "end").strip()
            chosen_cab = self.cab_var.get()
            rent_val = parse_float(self.rent_var.get(), 0.0) if chosen_cab != "Aucun" else 0.0

            if chosen_cab != "Aucun" and rent_val <= 0:
                raise ValueError("Veuillez saisir un loyer mensuel (DT) supérieur à 0 pour le cabinet choisi.")

            if self.tenant is None:
                target_id = self.db.create_tenant_with_optional_lease(
                    full_name=self.name_var.get(),
                    phone=self.phone_var.get(),
                    cin_number=self.cin_var.get(),
                    moulahadhat=notes,
                    cabinet_number="" if chosen_cab == "Aucun" else chosen_cab,
                    monthly_rent=rent_val,
                    due_day=self._unit_due_days.get(chosen_cab, 5),
                )
            else:
                target_id = self.tenant["id"]
                self.db.update_tenant_with_optional_lease(
                    tenant_id=target_id,
                    full_name=self.name_var.get(),
                    phone=self.phone_var.get(),
                    cin_number=self.cin_var.get(),
                    moulahadhat=notes,
                    cabinet_number="" if chosen_cab == "Aucun" else chosen_cab,
                    monthly_rent=rent_val,
                    due_day=self._unit_due_days.get(chosen_cab, 5),
                )

            self.on_saved(target_id)
            self.destroy()
        except Exception as exc:
            show_error("Erreur", str(exc))


class TenantsScreen(ctk.CTkFrame):
    """Écran Locataires pleine largeur."""

    def __init__(self, parent, db: DatabaseManager):
        super().__init__(parent, fg_color=BG_MAIN)
        self.db = db
        configure_treeview_style()
        self._search_after_id: str | None = None
        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._schedule_search())

        self._build_layout()
        self.refresh()

    def _build_layout(self) -> None:
        card = create_card(self)
        card.pack(fill="both", expand=True, padx=20, pady=16)

        bar = ctk.CTkFrame(card, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=(12, 8))

        ctk.CTkButton(
            bar,
            text="+ Nouveau Locataire",
            fg_color=SUCCESS,
            hover_color=SUCCESS_HOVER,
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._add_tenant,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            bar,
            text="Modifier / Moulahadhat",
            fg_color=PRIMARY,
            hover_color=PRIMARY_HOVER,
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._edit_tenant,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            bar,
            text="Libérer le Cabinet",
            fg_color=WARNING,
            hover_color="#B45309",
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._release_cabinet,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            bar,
            text="Supprimer",
            fg_color=DANGER,
            hover_color=DANGER_HOVER,
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._delete_tenant,
        ).pack(side="left")

        self.search_entry = ctk.CTkEntry(
            bar,
            textvariable=self.search_var,
            placeholder_text="Rechercher un locataire...",
            width=250,
            height=36,
        )
        self.search_entry.pack(side="right")

        self.tenant_tree = ttk.Treeview(
            card,
            columns=("name", "cabinet", "phone", "cin", "notes"),
            show="headings",
            style="Immo.Treeview",
            selectmode="browse",
        )
        for cid, title, w in [
            ("name", "Nom Complet", 220),
            ("cabinet", "Cabinet", 130),
            ("phone", "Téléphone", 140),
            ("cin", "CIN", 120),
            ("notes", "Moulahadhat", 330),
        ]:
            self.tenant_tree.heading(cid, text=title)
            self.tenant_tree.column(cid, width=w, minwidth=70)

        vsb = ttk.Scrollbar(card, orient="vertical", command=self.tenant_tree.yview)
        xsb = ttk.Scrollbar(card, orient="horizontal", command=self.tenant_tree.xview)
        self.tenant_tree.configure(yscrollcommand=vsb.set, xscrollcommand=xsb.set)
        xsb.pack(side="bottom", fill="x", padx=14, pady=(0, 8))
        self.tenant_tree.pack(side="left", fill="both", expand=True, padx=(14, 0), pady=0)
        vsb.pack(side="right", fill="y", padx=(0, 8), pady=0)
        self.tenant_tree.bind("<Double-1>", lambda e: self._edit_tenant() if is_treeview_cell_click(self.tenant_tree, e) else None)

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
        prev_sel = self.tenant_tree.selection()
        for item in self.tenant_tree.get_children():
            self.tenant_tree.delete(item)
        for t in self.db.get_all_tenants(self.search_var.get()):
            self.tenant_tree.insert(
                "",
                "end",
                iid=str(t["id"]),
                values=(
                    t["full_name"],
                    t.get("active_cabinet") or "-",
                    t.get("phone") or "-",
                    t.get("cin_number") or "-",
                    (t.get("moulahadhat") or "").replace("\n", " "),
                ),
            )
        if prev_sel and self.tenant_tree.exists(prev_sel[0]):
            self.tenant_tree.selection_set(prev_sel[0])

    def _add_tenant(self) -> None:
        open_single_modal(
            self,
            "_active_tenant_modal",
            lambda: _TenantModal(self, self.db, None, on_saved=lambda _id: self.refresh()),
        )

    def _edit_tenant(self) -> None:
        sel = self.tenant_tree.selection()
        if not sel:
            show_warning("Sélection requise", "Sélectionnez un locataire à modifier.")
            return
        tid = int(sel[0])
        tenant = self.db.get_tenant_by_id(tid)
        if tenant:
            open_single_modal(
                self,
                "_active_tenant_modal",
                lambda: _TenantModal(self, self.db, tenant, on_saved=lambda _id: self.refresh()),
            )

    def _release_cabinet(self) -> None:
        sel = self.tenant_tree.selection()
        if not sel:
            show_warning("Sélection requise", "Sélectionnez un locataire.")
            return
        tid = int(sel[0])
        active_leases = [l for l in self.db.get_all_leases(active_only=True) if l["tenant_id"] == tid]
        if not active_leases:
            show_info("Information", "Ce locataire n'occupe aucun cabinet actuellement.")
            return
        if len(active_leases) == 1:
            cab = active_leases[0]["cabinet_number"]
            if not confirm_dialog("Libérer le cabinet", f"Libérer le cabinet {cab} ? Il redeviendra Vacant."):
                return
            try:
                self.db.close_lease(active_leases[0]["id"])
                self.refresh()
                show_info("Cabinet libéré", f"Le cabinet {cab} est maintenant Vacant.")
            except Exception as exc:
                show_error("Erreur", str(exc))
            return

        # Plusieurs cabinets actifs : permettre de choisir lequel libérer
        def _build_release_win():
            win = ctk.CTkToplevel(self)
            win.title("Libérer un cabinet")
            win.configure(fg_color=BG_MAIN)
            center_modal(win, 380, 210)
            safe_grab(win)
            win.bind("<Escape>", lambda _e: win.destroy())
            card = create_card(win)
            card.pack(fill="both", expand=True, padx=14, pady=14)
            ctk.CTkLabel(card, text="Choisissez le cabinet à libérer :", font=ctk.CTkFont(size=13, weight="bold")).pack(
                anchor="w", padx=16, pady=(14, 6)
            )
            opts = [l["cabinet_number"] for l in active_leases] + ["Tous"]
            choice_var = ctk.StringVar(value=opts[0])
            ctk.CTkOptionMenu(card, values=opts, variable=choice_var, height=34, fg_color=PRIMARY).pack(
                fill="x", padx=16, pady=(0, 14)
            )

            def _confirm_rel() -> None:
                sel_cab = choice_var.get()
                targets = active_leases if sel_cab == "Tous" else [l for l in active_leases if l["cabinet_number"] == sel_cab]
                try:
                    for l in targets:
                        self.db.close_lease(l["id"])
                    win.destroy()
                    self.refresh()
                    show_info("Cabinet libéré", f"Cabinet(s) libéré(s) : {sel_cab}.")
                except Exception as exc:
                    show_error("Erreur", str(exc))

            btn_row = ctk.CTkFrame(card, fg_color="transparent")
            btn_row.pack(fill="x", padx=16, pady=(0, 12))
            ctk.CTkButton(btn_row, text="Annuler", fg_color=GRAY, width=100, height=36, command=win.destroy).pack(
                side="left"
            )
            ctk.CTkButton(
                btn_row, text="Confirmer", fg_color=SUCCESS, hover_color=SUCCESS_HOVER, height=36, command=_confirm_rel
            ).pack(side="right", fill="x", expand=True, padx=(8, 0))
            return win

        open_single_modal(self, "_active_release_modal", _build_release_win)

    def _delete_tenant(self) -> None:
        sel = self.tenant_tree.selection()
        if not sel:
            show_warning("Sélection requise", "Sélectionnez un locataire à supprimer.")
            return
        tid = int(sel[0])
        if not confirm_dialog("Confirmation", "Voulez-vous vraiment supprimer ce locataire ?"):
            return
        try:
            self.db.delete_tenant(tid)
            self.refresh()
        except Exception as exc:
            show_error("Suppression impossible", str(exc))
