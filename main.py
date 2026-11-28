"""Point d'entrée principal de l'application desktop DatlyLoyer."""

from __future__ import annotations

import sys
import traceback
from datetime import date, datetime

import customtkinter as ctk

from database import DatabaseManager
from ui.cabinets import CabinetsScreen
from ui.dashboard import DashboardScreen
from ui.payments import PaymentsScreen
from ui.settings import SettingsScreen
from ui.tenants import TenantsScreen
from ui.theme import (
    BG_MAIN,
    BG_SIDEBAR,
    BG_SIDEBAR_ACTIVE,
    BG_SIDEBAR_BTN,
    SUCCESS,
    show_error,
)


class DatlyLoyerApp(ctk.CTk):
    """Fenêtre principale native de DatlyLoyer."""

    def __init__(self, db: DatabaseManager | None = None):
        super().__init__()
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")

        self.db = db if db is not None else DatabaseManager()

        self.title("DatlyLoyer - Gestion d'Immeuble & Loyers")
        self._center_window(1320, 820)
        self.minsize(1100, 700)
        self.configure(fg_color=BG_MAIN)

        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        self.screens: dict[str, ctk.CTkFrame] = {}
        self.current_screen: str | None = None

        self._build_sidebar()
        self._build_screens()
        self.navigate("dashboard")

    def _center_window(self, width: int, height: int) -> None:
        self.update_idletasks()
        x = max(0, (self.winfo_screenwidth() - width) // 2)
        y = max(0, (self.winfo_screenheight() - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _build_sidebar(self) -> None:
        sidebar = ctk.CTkFrame(self, fg_color=BG_SIDEBAR, width=240, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)

        # En-tête Sidebar
        top = ctk.CTkFrame(sidebar, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(20, 18))

        ctk.CTkLabel(
            top,
            text="DatlyLoyer",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color="#FFFFFF",
        ).pack(anchor="w")

        # Boutons de navigation
        nav_items = [
            ("dashboard", "Accueil"),
            ("payments", "Loyers"),
            ("cabinets", "Cabinets"),
            ("tenants", "Locataires"),
            ("settings", "Documents"),
        ]
        for key, label in nav_items:
            btn = ctk.CTkButton(
                sidebar,
                text=label,
                anchor="w",
                height=44,
                corner_radius=8,
                fg_color=BG_SIDEBAR_BTN,
                hover_color=BG_SIDEBAR_ACTIVE,
                text_color="#F8FAFC",
                font=ctk.CTkFont(size=13, weight="bold"),
                command=lambda k=key: self.navigate(k),
            )
            btn.pack(fill="x", padx=12, pady=4)
            self.nav_buttons[key] = btn

        # Badge statut bas de sidebar
        bottom = ctk.CTkFrame(sidebar, fg_color="#1E293B", corner_radius=10)
        bottom.pack(side="bottom", fill="x", padx=12, pady=16)

        self.date_lbl = ctk.CTkLabel(
            bottom,
            text=date.today().strftime("%d/%m/%Y"),
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#E2E8F0",
        )
        self.date_lbl.pack(anchor="w", padx=12, pady=(10, 2))
        ctk.CTkLabel(
            bottom,
            text="Base de données : Connectée",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=SUCCESS,
        ).pack(anchor="w", padx=12, pady=(0, 10))

    def _build_screens(self) -> None:
        self.content_area = ctk.CTkFrame(self, fg_color=BG_MAIN, corner_radius=0)
        self.content_area.grid(row=0, column=1, sticky="nsew")
        self.content_area.grid_rowconfigure(0, weight=1)
        self.content_area.grid_columnconfigure(0, weight=1)

        self.screens["dashboard"] = DashboardScreen(
            self.content_area, self.db, on_navigate=self.navigate
        )
        self.screens["payments"] = PaymentsScreen(self.content_area, self.db)
        self.screens["cabinets"] = CabinetsScreen(self.content_area, self.db)
        self.screens["tenants"] = TenantsScreen(self.content_area, self.db)
        self.screens["settings"] = SettingsScreen(self.content_area, self.db)

    def navigate(self, key: str, selected_cabinet: str | None = None) -> None:
        """Bascule vers l'écran demandé et rafraîchit ses données."""
        if key not in self.screens:
            return
        self.current_screen = key
        self.date_lbl.configure(text=date.today().strftime("%d/%m/%Y"))
        for k, btn in self.nav_buttons.items():
            btn.configure(fg_color=BG_SIDEBAR_ACTIVE if k == key else BG_SIDEBAR_BTN)

        for k, scr in self.screens.items():
            if k == key:
                scr.grid(row=0, column=0, sticky="nsew")
            else:
                scr.grid_forget()

        target = self.screens[key]
        if hasattr(target, "refresh"):
            target.refresh()
        if key == "cabinets" and selected_cabinet:
            target.select_cabinet(selected_cabinet)  # type: ignore[attr-defined]

    def report_callback_exception(self, exc, val, tb) -> None:
        """Empêche tout crash Tkinter : journalise l'erreur et affiche un message clair."""
        err_text = "".join(traceback.format_exception(exc, val, tb))
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            log_path = self.db.data_dir / "error.log"
            if log_path.exists() and log_path.stat().st_size > 1_048_576:
                old_log = self.db.data_dir / "error.log.old"
                log_path.replace(old_log)
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(f"[{stamp}]\n{err_text}\n")
        except Exception:
            pass
        try:
            if self.winfo_exists():
                show_error("Erreur", f"Une erreur s'est produite :\n{val}")
        except Exception:
            pass


def main() -> None:
    try:
        app = DatlyLoyerApp()
    except Exception as exc:
        try:
            import tkinter as tk
            from tkinter import messagebox
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror(
                "Erreur de démarrage",
                f"Impossible de démarrer DatlyLoyer (vérifiez les droits d'écriture du dossier) :\n{exc}",
            )
            root.destroy()
        except Exception:
            pass
        raise

    def _global_hook(exc, val, tb) -> None:
        app.report_callback_exception(exc, val, tb)

    prev_hook = sys.excepthook
    sys.excepthook = _global_hook
    try:
        app.mainloop()
    finally:
        sys.excepthook = prev_hook


if __name__ == "__main__":
    main()
