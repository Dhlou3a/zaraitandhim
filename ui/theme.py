"""Thème visuel, couleurs, styles et composants partagés pour DatlyLoyer."""

from __future__ import annotations

import calendar
from datetime import date
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable

import customtkinter as ctk
from PIL import Image

from utils import FRENCH_MONTHS, open_file_in_os

# Palette commerciale haute lisibilité
BG_MAIN = "#F1F5F9"
BG_CARD = "#FFFFFF"
BG_SIDEBAR = "#0F172A"
BG_SIDEBAR_BTN = "#1E293B"
BG_SIDEBAR_ACTIVE = "#1E3A8A"

PRIMARY = "#1E3A8A"
PRIMARY_HOVER = "#172554"
SUCCESS = "#059669"
SUCCESS_HOVER = "#047857"
WARNING = "#D97706"
DANGER = "#DC2626"
DANGER_HOVER = "#B91C1C"
INFO = "#2563EB"
GRAY = "#64748B"
GRAY_LIGHT = "#E2E8F0"

TEXT_DARK = "#0F172A"
TEXT_MUTED = "#475569"
BORDER = "#CBD5E1"

STATUS_STYLES = {
    "Payé": {"bg": "#DCFCE7", "fg": "#166534", "badge": "PAYÉ"},
    "Partiel": {"bg": "#FFEDD5", "fg": "#9A3412", "badge": "PARTIEL"},
    "En Retard": {"bg": "#FEE2E2", "fg": "#991B1B", "badge": "EN RETARD"},
    "Impayé": {"bg": "#DBEAFE", "fg": "#1E40AF", "badge": "À PAYER"},
    "Vacant": {"bg": "#F1F5F9", "fg": "#475569", "badge": "LOCAL VACANT"},
    "Maintenance": {"bg": "#FEF3C7", "fg": "#92400E", "badge": "MAINTENANCE"},
}


def configure_treeview_style() -> None:
    """Configure un style propre et moderne pour les tableaux ttk.Treeview."""
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure(
        "Immo.Treeview",
        background="#FFFFFF",
        foreground=TEXT_DARK,
        fieldbackground="#FFFFFF",
        rowheight=32,
        font=("Segoe UI", 11),
        borderwidth=0,
    )
    style.configure(
        "Immo.Treeview.Heading",
        background="#E2E8F0",
        foreground=TEXT_DARK,
        font=("Segoe UI", 11, "bold"),
        relief="flat",
        padding=(8, 6),
    )
    style.map(
        "Immo.Treeview",
        background=[("selected", "#DBEAFE")],
        foreground=[("selected", TEXT_DARK)],
    )


def create_card(parent, **kwargs) -> ctk.CTkFrame:
    """Crée une carte blanche avec bordure légère."""
    return ctk.CTkFrame(
        parent,
        fg_color=BG_CARD,
        corner_radius=12,
        border_width=1,
        border_color=BORDER,
        **kwargs,
    )


def confirm_dialog(title: str, message: str) -> bool:
    """Affiche une boîte de confirmation Oui/Non en français."""
    return bool(messagebox.askyesno(title, message))


def show_info(title: str, message: str) -> None:
    messagebox.showinfo(title, message)


def show_warning(title: str, message: str) -> None:
    messagebox.showwarning(title, message)


def show_error(title: str, message: str) -> None:
    messagebox.showerror(title, message)


def center_modal(win: ctk.CTkToplevel, width: int, height: int) -> None:
    """Centre une fenêtre modale sur l'écran."""
    win.update_idletasks()
    x = max(0, (win.winfo_screenwidth() - width) // 2)
    y = max(0, (win.winfo_screenheight() - height) // 2)
    win.geometry(f"{width}x{height}+{x}+{y}")


def safe_grab(win: ctk.CTkToplevel) -> None:
    """Applique grab_set de manière sécurisée sans jamais planter sur macOS/Windows."""
    def _do_grab() -> None:
        try:
            if win.winfo_exists():
                win.lift()
                win.focus_force()
                win.grab_set()
        except Exception:
            pass

    win.after(60, _do_grab)


def open_single_modal(owner, attr_name: str, factory: Callable[[], ctk.CTkToplevel]):
    """Empêche l'ouverture de modals en double lors d'un double-clic rapide."""
    existing = getattr(owner, attr_name, None)
    if existing is not None:
        try:
            if existing.winfo_exists():
                existing.lift()
                existing.focus_force()
                return existing
        except Exception:
            pass
    modal = factory()
    setattr(owner, attr_name, modal)
    return modal


def is_treeview_cell_click(tree: ttk.Treeview, event) -> bool:
    """Vérifie que le clic est bien sur une ligne de données (et non sur l'en-tête)."""
    try:
        return tree.identify_region(event.x, event.y) in ("cell", "tree")
    except Exception:
        return True


class ImageViewerModal(ctk.CTkToplevel):
    """Fenêtre de visualisation haute netteté pour une photo preuve de paiement."""

    def __init__(self, parent, image_path: Path, title: str = "Preuve de Paiement"):
        super().__init__(parent)
        self.title(title)
        self.configure(fg_color=BG_MAIN)
        self.image_path = Path(image_path)
        center_modal(self, 760, 620)
        safe_grab(self)
        self.bind("<Escape>", lambda _e: self.destroy())

        header = ctk.CTkFrame(self, fg_color=BG_CARD, height=56, corner_radius=0)
        header.pack(fill="x", side="top")
        ctk.CTkLabel(
            header,
            text=title,
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=TEXT_DARK,
        ).pack(side="left", padx=16, pady=12)

        if self.image_path.exists():
            ctk.CTkButton(
                header,
                text="Ouvrir dans le système",
                fg_color=PRIMARY,
                hover_color=PRIMARY_HOVER,
                height=34,
                command=lambda: open_file_in_os(self.image_path),
            ).pack(side="right", padx=16, pady=10)

        body = create_card(self)
        body.pack(fill="both", expand=True, padx=16, pady=16)

        if not self.image_path.exists():
            ctk.CTkLabel(
                body,
                text="Fichier image introuvable sur le disque.",
                font=ctk.CTkFont(size=14),
                text_color=DANGER,
            ).pack(expand=True)
            return

        try:
            with Image.open(self.image_path) as img:
                pil_img = img.copy()
            max_w, max_h = 680, 480
            ratio = min(max_w / pil_img.width, max_h / pil_img.height, 1.0)
            disp_size = (max(1, int(pil_img.width * ratio)), max(1, int(pil_img.height * ratio)))
            ctk_img = ctk.CTkImage(light_image=pil_img, size=disp_size)
            lbl = ctk.CTkLabel(body, image=ctk_img, text="")
            lbl.image = ctk_img
            lbl.pack(expand=True, padx=12, pady=12)
        except Exception as exc:
            ctk.CTkLabel(
                body,
                text=f"Impossible d'afficher l'image : {exc}",
                text_color=DANGER,
            ).pack(expand=True)


class CalendarModal(ctk.CTkToplevel):
    """Calendrier visuel en français (sélection d'une date, d'un mois ou de tout afficher)."""

    def __init__(
        self,
        parent,
        initial_date: date | None = None,
        on_select: Callable | None = None,
        allow_all: bool = False,
    ):
        super().__init__(parent)
        self.on_select = on_select
        self.allow_all = allow_all
        self.selected_date = initial_date or date.today()
        self.view_year = self.selected_date.year
        self.view_month = self.selected_date.month

        self.title("Calendrier")
        self.configure(fg_color=BG_MAIN)
        center_modal(self, 360, 410)
        safe_grab(self)
        self.bind("<Escape>", lambda _e: self.destroy())

        card = create_card(self)
        card.pack(fill="both", expand=True, padx=12, pady=12)

        # Barre Année / Mois
        nav = ctk.CTkFrame(card, fg_color=PRIMARY, corner_radius=8)
        nav.pack(fill="x", padx=10, pady=(10, 8))

        ctk.CTkButton(
            nav, text="<<", width=34, height=32, fg_color="transparent", hover_color=PRIMARY_HOVER, command=self._prev_year
        ).pack(side="left", padx=2)
        ctk.CTkButton(
            nav, text="<", width=30, height=32, fg_color="transparent", hover_color=PRIMARY_HOVER, command=self._prev_month
        ).pack(side="left", padx=2)

        self.title_lbl = ctk.CTkLabel(
            nav, text="", font=ctk.CTkFont(size=14, weight="bold"), text_color="#FFFFFF"
        )
        self.title_lbl.pack(side="left", fill="x", expand=True)

        ctk.CTkButton(
            nav, text=">", width=30, height=32, fg_color="transparent", hover_color=PRIMARY_HOVER, command=self._next_month
        ).pack(side="right", padx=2)
        ctk.CTkButton(
            nav, text=">>", width=34, height=32, fg_color="transparent", hover_color=PRIMARY_HOVER, command=self._next_year
        ).pack(side="right", padx=2)

        # Jours de la semaine
        days_hdr = ctk.CTkFrame(card, fg_color="transparent")
        days_hdr.pack(fill="x", padx=10, pady=(2, 4))
        for i, d_name in enumerate(["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]):
            days_hdr.grid_columnconfigure(i, weight=1, uniform="cal")
            ctk.CTkLabel(
                days_hdr, text=d_name, font=ctk.CTkFont(size=11, weight="bold"), text_color=TEXT_MUTED
            ).grid(row=0, column=i)

        self.grid_frame = ctk.CTkFrame(card, fg_color="transparent")
        self.grid_frame.pack(fill="both", expand=True, padx=10, pady=2)
        for i in range(7):
            self.grid_frame.grid_columnconfigure(i, weight=1, uniform="cal")

        # Boutons bas
        footer = ctk.CTkFrame(card, fg_color="transparent")
        footer.pack(fill="x", padx=10, pady=(6, 10))
        ctk.CTkButton(
            footer,
            text="Aujourd'hui",
            fg_color=SUCCESS,
            hover_color=SUCCESS_HOVER,
            height=32,
            command=lambda: self._pick_day(date.today()),
        ).pack(side="left", fill="x", expand=True, padx=(0, 4 if self.allow_all else 0))

        if self.allow_all:
            ctk.CTkButton(
                footer,
                text="Tout le mois",
                fg_color=PRIMARY,
                hover_color=PRIMARY_HOVER,
                height=32,
                command=self._pick_month,
            ).pack(side="left", fill="x", expand=True, padx=(0, 4))
            ctk.CTkButton(
                footer,
                text="Tout",
                fg_color=GRAY,
                hover_color="#475569",
                height=32,
                command=self._pick_all,
            ).pack(side="right", fill="x", expand=True)

        self._render_days()

    def _prev_month(self) -> None:
        if self.view_month == 1:
            if self.view_year <= 1900:
                return
            self.view_month = 12
            self.view_year -= 1
        else:
            self.view_month -= 1
        self._render_days()

    def _next_month(self) -> None:
        if self.view_month == 12:
            if self.view_year >= 2999:
                return
            self.view_month = 1
            self.view_year += 1
        else:
            self.view_month += 1
        self._render_days()

    def _prev_year(self) -> None:
        self.view_year = max(1900, self.view_year - 1)
        self._render_days()

    def _next_year(self) -> None:
        self.view_year = min(2999, self.view_year + 1)
        self._render_days()

    def _render_days(self) -> None:
        self.title_lbl.configure(text=f"{FRENCH_MONTHS[self.view_month - 1]} {self.view_year}")
        for w in self.grid_frame.winfo_children():
            w.destroy()

        today = date.today()
        cal = calendar.monthcalendar(self.view_year, self.view_month)
        for r_idx, week in enumerate(cal):
            for c_idx, day_num in enumerate(week):
                if day_num == 0:
                    continue
                d_obj = date(self.view_year, self.view_month, day_num)
                is_selected = d_obj == self.selected_date
                is_today = d_obj == today
                fg = PRIMARY if is_selected else ("#DBEAFE" if is_today else "#F8FAFC")
                tc = "#FFFFFF" if is_selected else TEXT_DARK
                ctk.CTkButton(
                    self.grid_frame,
                    text=str(day_num),
                    width=34,
                    height=34,
                    fg_color=fg,
                    hover_color="#BFDBFE" if not is_selected else PRIMARY_HOVER,
                    text_color=tc,
                    font=ctk.CTkFont(size=12, weight="bold" if (is_selected or is_today) else "normal"),
                    command=lambda d=d_obj: self._pick_day(d),
                ).grid(row=r_idx, column=c_idx, padx=2, pady=2, sticky="nsew")

    def _pick_day(self, picked: date) -> None:
        cb = self.on_select
        payload = ("day", picked) if self.allow_all else picked
        self.destroy()
        if cb:
            cb(payload)

    def _pick_month(self) -> None:
        cb = self.on_select
        payload = ("month", (self.view_year, self.view_month))
        self.destroy()
        if cb:
            cb(payload)

    def _pick_all(self) -> None:
        cb = self.on_select
        self.destroy()
        if cb:
            cb(("all", None))


class DatePickerField(ctk.CTkButton):
    """Bouton de sélection de date ouvrant le calendrier visuel au clic."""

    def __init__(self, parent, variable: ctk.StringVar, **kwargs):
        self.var = variable
        super().__init__(
            parent,
            text=self.var.get() or date.today().isoformat(),
            fg_color="#F8FAFC",
            hover_color="#E2E8F0",
            text_color=TEXT_DARK,
            border_width=1,
            border_color=BORDER,
            height=36,
            anchor="w",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._open_calendar,
            **kwargs,
        )
        self.var.trace_add("write", lambda *_: self._sync_text())

    def _sync_text(self) -> None:
        self.configure(text=self.var.get() or date.today().isoformat())

    def _open_calendar(self) -> None:
        try:
            parts = [int(x) for x in (self.var.get() or "").split("-")]
            init_d = date(parts[0], parts[1], parts[2]) if len(parts) == 3 else date.today()
        except Exception:
            init_d = date.today()
        open_single_modal(
            self,
            "_active_cal_modal",
            lambda: CalendarModal(
                self,
                initial_date=init_d,
                on_select=lambda d: self.var.set(d.isoformat()) if isinstance(d, date) else None,
            ),
        )
