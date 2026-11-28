"""Écran 1 : Vue d'Ensemble (Tableau de bord principal & Plan par étage)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Callable

import customtkinter as ctk

from database import DatabaseManager
from ui.payment_modal import PaymentModal
from ui.theme import (
    BG_MAIN,
    BORDER,
    GRAY,
    PRIMARY,
    PRIMARY_HOVER,
    STATUS_STYLES,
    SUCCESS,
    SUCCESS_HOVER,
    TEXT_DARK,
    TEXT_MUTED,
    create_card,
    open_single_modal,
    show_info,
)
from utils import compute_due_date, compute_payment_status, floor_label_fr, format_dt


class DashboardScreen(ctk.CTkFrame):
    """Écran principal affichant les KPIs et la carte des cabinets par étage."""

    def __init__(
        self,
        parent,
        db: DatabaseManager,
        on_navigate: Callable[[str, str | None], None],
    ):
        super().__init__(parent, fg_color=BG_MAIN)
        self.db = db
        self.on_navigate = on_navigate

        today = date.today()
        self.selected_month = today.month
        self.selected_year = today.year

        self.scroll_area = ctk.CTkScrollableFrame(self, fg_color=BG_MAIN)
        self.scroll_area.pack(fill="both", expand=True, padx=20, pady=16)

        self.refresh()

    def refresh(self) -> None:
        today = date.today()
        self.selected_month = today.month
        self.selected_year = today.year
        data = self.db.get_dashboard_data(self.selected_month, self.selected_year)

        # Vider la zone scrollable
        for w in self.scroll_area.winfo_children():
            w.destroy()

        units = data["units"]
        if not units:
            self._render_empty_guide()
            return

        # Grouper par étage
        floors: dict[int, list[dict]] = defaultdict(list)
        for u in units:
            floors[int(u["floor"])].append(u)

        for floor_num in sorted(floors.keys()):
            self._render_floor_section(floor_num, floors[floor_num])

    def _render_empty_guide(self) -> None:
        guide = create_card(self.scroll_area)
        guide.pack(fill="x", padx=40, pady=30)

        ctk.CTkLabel(
            guide,
            text="DatlyLoyer",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color=PRIMARY,
        ).pack(pady=(28, 16))

        steps_frame = ctk.CTkFrame(guide, fg_color="transparent")
        steps_frame.pack(fill="x", padx=32, pady=(0, 28))
        for i in range(2):
            steps_frame.grid_columnconfigure(i, weight=1, uniform="step")

        steps = [
            (
                "1",
                "Cabinets",
                "+ Nouveau Cabinet",
                PRIMARY,
                lambda: self.on_navigate("cabinets", None),
            ),
            (
                "2",
                "Locataires",
                "+ Nouveau Locataire",
                SUCCESS,
                lambda: self.on_navigate("tenants", None),
            ),
        ]

        for idx, (step_num, title, btn_txt, btn_col, cmd) in enumerate(steps):
            box = ctk.CTkFrame(steps_frame, fg_color="#F8FAFC", corner_radius=10, border_width=1, border_color=BORDER)
            box.grid(row=0, column=idx, sticky="nsew", padx=8, pady=4)
            ctk.CTkLabel(
                box, text=f"Étape {step_num}", font=ctk.CTkFont(size=12, weight="bold"), text_color=PRIMARY
            ).pack(anchor="w", padx=16, pady=(14, 2))
            ctk.CTkLabel(
                box, text=title, font=ctk.CTkFont(size=16, weight="bold"), text_color=TEXT_DARK
            ).pack(anchor="w", padx=16, pady=(0, 16))
            ctk.CTkButton(
                box,
                text=btn_txt,
                fg_color=btn_col,
                hover_color=SUCCESS_HOVER if btn_col == SUCCESS else PRIMARY_HOVER,
                height=38,
                font=ctk.CTkFont(size=13, weight="bold"),
                command=cmd,
            ).pack(fill="x", padx=16, pady=(0, 16), side="bottom")

    def _render_floor_section(self, floor_num: int, unit_list: list[dict]) -> None:
        sec_header = ctk.CTkFrame(self.scroll_area, fg_color="transparent")
        sec_header.pack(fill="x", pady=(10, 6))
        ctk.CTkLabel(
            sec_header,
            text=f"{floor_label_fr(floor_num)} ({len(unit_list)} local/locaux)",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=TEXT_DARK,
        ).pack(side="left")

        grid = ctk.CTkFrame(self.scroll_area, fg_color="transparent")
        grid.pack(fill="x", pady=(0, 8))
        for c in range(3):
            grid.grid_columnconfigure(c, weight=1, uniform="cab")

        for idx, u in enumerate(unit_list):
            row_i, col_i = divmod(idx, 3)
            self._render_cabinet_card(grid, u, row_i, col_i)

    def _render_cabinet_card(self, parent, u: dict, row: int, col: int) -> None:
        card = create_card(parent)
        card.grid(row=row, column=col, sticky="nsew", padx=6, pady=6)

        has_lease = u.get("lease_id") is not None
        if not has_lease:
            status_key = "Maintenance" if u.get("unit_status") == "Maintenance" else "Vacant"
        else:
            if u.get("payment_status"):
                status_key = u["payment_status"]
            else:
                due_d = compute_due_date(self.selected_year, self.selected_month, u.get("payment_due_day") or 5)
                status_key = compute_payment_status(u.get("monthly_rent") or 0.0, 0.0, due_d)

        st = STATUS_STYLES.get(status_key, STATUS_STYLES["Vacant"])

        # Ligne 1 : Badge Numéro Cabinet + Étage
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(12, 4))

        badge = ctk.CTkLabel(
            top,
            text=f"  {u['cabinet_number']}  ",
            fg_color=PRIMARY if has_lease else GRAY,
            text_color="#FFFFFF",
            corner_radius=6,
            font=ctk.CTkFont(size=13, weight="bold"),
            height=26,
        )
        badge.pack(side="left")

        ctk.CTkLabel(
            top,
            text=floor_label_fr(int(u["floor"])),
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=TEXT_MUTED,
        ).pack(side="right")

        # Locataire
        if has_lease:
            tenant_disp = u.get("business_name") or u.get("full_name") or "Occupé"
            if len(tenant_disp) > 30:
                tenant_disp = tenant_disp[:27] + "..."
            tenant_color = TEXT_DARK
        else:
            tenant_disp = "LOCAL VACANT"
            tenant_color = GRAY

        ctk.CTkLabel(
            card,
            text=tenant_disp,
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=tenant_color,
            anchor="w",
            wraplength=250,
        ).pack(fill="x", padx=14, pady=(4, 6))

        # Pilule de statut
        pill = ctk.CTkLabel(
            card,
            text=f"  {st['badge']}  ",
            fg_color=st["bg"],
            text_color=st["fg"],
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            height=28,
        )
        pill.pack(anchor="w", padx=14, pady=(0, 8))

        # Ligne d'argent
        if has_lease:
            expected = float(u.get("amount_expected") or u.get("monthly_rent") or 0.0)
            paid = float(u.get("amount_paid") or 0.0)
            money_txt = f"Payé : {format_dt(paid)}  /  Loyer : {format_dt(expected)}"
        else:
            def_rent = float(u.get("default_rent") or 0.0)
            money_txt = f"Loyer : {format_dt(def_rent)}" if def_rent > 0 else "-"

        ctk.CTkLabel(
            card,
            text=money_txt,
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=TEXT_DARK,
        ).pack(anchor="w", padx=14, pady=(0, 6))

        # Badges visuels Moulahadhat / Photo
        badges_row = ctk.CTkFrame(card, fg_color="transparent", height=20)
        badges_row.pack(fill="x", padx=14, pady=(0, 8))
        has_notes = bool((u.get("tenant_moulahadhat") or "").strip() or (u.get("payment_moulahadhat") or "").strip())
        has_photo = bool((u.get("proof_photo_path") or "").strip())
        if has_notes:
            ctk.CTkLabel(
                badges_row,
                text="Moulahadhat",
                fg_color="#FEF9C3",
                text_color="#854D0E",
                corner_radius=6,
                font=ctk.CTkFont(size=10, weight="bold"),
                padx=6,
            ).pack(side="left", padx=(0, 6))
        if has_photo:
            ctk.CTkLabel(
                badges_row,
                text="Preuve Photo",
                fg_color="#E0E7FF",
                text_color="#1E40AF",
                corner_radius=6,
                font=ctk.CTkFont(size=10, weight="bold"),
                padx=6,
            ).pack(side="left")

        # Boutons d'action directe
        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill="x", padx=14, pady=(4, 12))

        if has_lease:
            ctk.CTkButton(
                btns,
                text="Encaisser",
                fg_color=SUCCESS,
                hover_color=SUCCESS_HOVER,
                height=34,
                font=ctk.CTkFont(size=12, weight="bold"),
                command=lambda unit=u: self._quick_pay(unit),
            ).pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(
            btns,
            text="Historique",
            fg_color=PRIMARY,
            hover_color=PRIMARY_HOVER,
            height=34,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda cab=u["cabinet_number"]: self.on_navigate("cabinets", cab),
        ).pack(side="left", fill="x", expand=True)

    def _quick_pay(self, unit: dict) -> None:
        payment_id = unit.get("payment_id")
        if payment_id is None:
            # Générer automatiquement le mois si l'utilisateur clique Encaisser avant de cliquer Générer
            self.db.generate_monthly_rents(self.selected_month, self.selected_year)
            refreshed = self.db.get_dashboard_data(self.selected_month, self.selected_year)
            for item in refreshed["units"]:
                if item["cabinet_number"] == unit["cabinet_number"]:
                    payment_id = item.get("payment_id")
                    break
        if payment_id is not None:
            open_single_modal(
                self,
                "_active_payment_modal",
                lambda: PaymentModal(self, self.db, int(payment_id), on_saved=self.refresh),
            )
        else:
            show_info(
                "Aucune échéance",
                "Aucune échéance à encaisser pour ce mois (vérifiez la date de début du bail).",
            )
