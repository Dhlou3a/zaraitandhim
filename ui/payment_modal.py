"""Fenêtre popup ultra-simple d'encaissement et modification de paiement."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from tkinter import filedialog
from typing import Callable

import customtkinter as ctk
from PIL import Image

from database import DatabaseManager
from ui.theme import (
    BG_CARD,
    BG_MAIN,
    BORDER,
    DANGER,
    GRAY,
    PRIMARY,
    PRIMARY_HOVER,
    SUCCESS,
    SUCCESS_HOVER,
    TEXT_DARK,
    TEXT_MUTED,
    DatePickerField,
    center_modal,
    safe_grab,
    show_error,
    show_info,
)
from utils import (
    PAYMENT_METHODS,
    copy_file_to_data,
    format_dt,
    month_name_fr,
    parse_float,
    resolve_data_path,
)


class PaymentModal(ctk.CTkToplevel):
    """Popup d'encaissement avec preuve photo et Moulahadhat."""

    def __init__(
        self,
        parent,
        db: DatabaseManager,
        payment_id: int,
        on_saved: Callable[[], None] | None = None,
    ):
        super().__init__(parent)
        self.db = db
        self.payment_id = payment_id
        self.on_saved = on_saved
        self.proof_rel_path: str = ""
        self._orig_proof: str = ""
        self._temp_proofs: list[str] = []
        self._saved: bool = False
        self._preview_img = None

        self.payment = self.db.get_payment_by_id(payment_id)
        if not self.payment:
            show_error("Erreur", "Paiement introuvable.")
            self.destroy()
            return

        self.title(f"Encaisser — {self.payment['cabinet_number']}")
        self.configure(fg_color=BG_MAIN)
        center_modal(self, 620, 740)
        safe_grab(self)
        self.bind("<Escape>", lambda _e: self.destroy())

        self.proof_rel_path = self.payment.get("proof_photo_path") or ""
        self._orig_proof = self.proof_rel_path

        self._build_ui()

    def _build_ui(self) -> None:
        p = self.payment
        expected = float(p["amount_expected"])
        paid = float(p["amount_paid"])
        remaining = max(0.0, round(expected - paid, 3))
        period_str = f"{month_name_fr(int(p['period_month']))} {p['period_year']}"

        # En-tête récapitulatif
        header = ctk.CTkFrame(self, fg_color=PRIMARY, corner_radius=0)
        header.pack(fill="x")
        ctk.CTkLabel(
            header,
            text=f"Encaissement - {p['cabinet_number']} ({period_str})",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color="#FFFFFF",
        ).pack(anchor="w", padx=20, pady=(14, 2))
        tenant_label = p.get("business_name") or p.get("full_name") or ""
        ctk.CTkLabel(
            header,
            text=f"Locataire : {tenant_label}   |   Loyer : {format_dt(expected)}   |   Reste : {format_dt(remaining)}",
            font=ctk.CTkFont(size=12),
            text_color="#E2E8F0",
        ).pack(anchor="w", padx=20, pady=(0, 14))

        scroll = ctk.CTkScrollableFrame(self, fg_color=BG_MAIN)
        scroll.pack(fill="both", expand=True, padx=16, pady=12)

        card = ctk.CTkFrame(scroll, fg_color=BG_CARD, corner_radius=12, border_width=1, border_color=BORDER)
        card.pack(fill="x", pady=4)

        # Montant Payé + Bouton Tout Payer
        amt_lbl = "Montant Total Payé (DT)"
        if paid > 0 and remaining > 0:
            amt_lbl = f"Montant Total Payé (DT) - déjà versé : {format_dt(paid)}, reste : {format_dt(remaining)}"
        ctk.CTkLabel(
            card,
            text=amt_lbl,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_DARK,
        ).pack(anchor="w", padx=16, pady=(14, 4))

        amt_row = ctk.CTkFrame(card, fg_color="transparent")
        amt_row.pack(fill="x", padx=16, pady=(0, 10))

        self.amount_var = ctk.StringVar(value=f"{paid:.3f}" if paid > 0 else f"{expected:.3f}")
        self.amount_entry = ctk.CTkEntry(
            amt_row,
            textvariable=self.amount_var,
            height=38,
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self.amount_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(
            amt_row,
            text="Tout Payer (Montant Complet)",
            fg_color=SUCCESS,
            hover_color=SUCCESS_HOVER,
            height=38,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: self.amount_var.set(f"{expected:.3f}"),
        ).pack(side="right")

        # Date limite (Échéance) & Date de paiement
        dates_row = ctk.CTkFrame(card, fg_color="transparent")
        dates_row.pack(fill="x", padx=16, pady=(4, 10))
        dates_row.grid_columnconfigure(0, weight=1)
        dates_row.grid_columnconfigure(1, weight=1)

        f_due = ctk.CTkFrame(dates_row, fg_color="transparent")
        f_due.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ctk.CTkLabel(
            f_due, text="Date limite (Échéance)", font=ctk.CTkFont(size=12, weight="bold"), text_color=TEXT_DARK
        ).pack(anchor="w", pady=(0, 4))
        self.due_date_var = ctk.StringVar(value=p.get("due_date") or date.today().isoformat())
        DatePickerField(f_due, self.due_date_var).pack(fill="x")

        f_pay = ctk.CTkFrame(dates_row, fg_color="transparent")
        f_pay.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        ctk.CTkLabel(
            f_pay, text="Date de paiement", font=ctk.CTkFont(size=12, weight="bold"), text_color=TEXT_DARK
        ).pack(anchor="w", pady=(0, 4))
        self.date_var = ctk.StringVar(value=p.get("payment_date") or date.today().isoformat())
        DatePickerField(f_pay, self.date_var).pack(fill="x")

        # Mode de paiement
        ctk.CTkLabel(
            card,
            text="Mode de paiement",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_DARK,
        ).pack(anchor="w", padx=16, pady=(4, 4))

        initial_method = p.get("payment_method") if p.get("payment_method") in PAYMENT_METHODS else "Espèces"
        self.method_var = ctk.StringVar(value=initial_method)
        self.method_seg = ctk.CTkSegmentedButton(
            card,
            values=PAYMENT_METHODS,
            variable=self.method_var,
            height=36,
            selected_color=PRIMARY,
            selected_hover_color=PRIMARY_HOVER,
            command=self._on_method_change,
        )
        self.method_seg.pack(fill="x", padx=16, pady=(0, 10))

        # Champs conditionnels Chèque (dans un conteneur dédié pour garder l'ordre exact)
        self.check_holder = ctk.CTkFrame(card, fg_color="transparent")
        self.check_holder.pack(fill="x", padx=16, pady=0)
        self.check_frame = ctk.CTkFrame(self.check_holder, fg_color="#F8FAFC", corner_radius=8)
        self.check_num_var = ctk.StringVar(value=p.get("check_number") or "")
        self.bank_var = ctk.StringVar(value=p.get("bank_name") or "")

        ctk.CTkLabel(
            self.check_frame, text="Numéro de Chèque", font=ctk.CTkFont(size=12, weight="bold")
        ).pack(anchor="w", padx=12, pady=(8, 2))
        ctk.CTkEntry(self.check_frame, textvariable=self.check_num_var, height=34).pack(
            fill="x", padx=12, pady=(0, 6)
        )
        ctk.CTkLabel(
            self.check_frame, text="Nom de la Banque", font=ctk.CTkFont(size=12, weight="bold")
        ).pack(anchor="w", padx=12, pady=(2, 2))
        ctk.CTkEntry(self.check_frame, textvariable=self.bank_var, height=34).pack(
            fill="x", padx=12, pady=(0, 10)
        )
        self._on_method_change(initial_method)

        # Photo Preuve de paiement
        ctk.CTkLabel(
            card,
            text="Preuve de Paiement (Chèque, Virement, Reçu)",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_DARK,
        ).pack(anchor="w", padx=16, pady=(8, 4))

        photo_btns = ctk.CTkFrame(card, fg_color="transparent")
        photo_btns.pack(fill="x", padx=16, pady=(0, 8))

        ctk.CTkButton(
            photo_btns,
            text="Joindre Photo Preuve de Paiement",
            fg_color=PRIMARY,
            hover_color=PRIMARY_HOVER,
            height=36,
            command=self._pick_photo,
        ).pack(side="left", padx=(0, 8))

        self.remove_photo_btn = ctk.CTkButton(
            photo_btns,
            text="Retirer Photo",
            fg_color=DANGER,
            hover_color="#B91C1C",
            height=36,
            width=130,
            command=self._remove_photo,
        )
        self.remove_photo_btn.pack(side="left")

        self.preview_label = ctk.CTkLabel(
            card,
            text="Aucune photo jointe",
            text_color=TEXT_MUTED,
            font=ctk.CTkFont(size=12),
        )
        self.preview_label.pack(padx=16, pady=(2, 10))
        self._refresh_photo_preview()

        # Moulahadhat
        ctk.CTkLabel(
            card,
            text="Moulahadhat (Remarques sur ce paiement)",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_DARK,
        ).pack(anchor="w", padx=16, pady=(4, 4))

        self.notes_box = ctk.CTkTextbox(card, height=84, border_width=1, border_color=BORDER)
        self.notes_box.pack(fill="x", padx=16, pady=(0, 16))
        if p.get("moulahadhat"):
            self.notes_box.insert("1.0", p["moulahadhat"])

        # Boutons bas
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=16, pady=(4, 14))

        ctk.CTkButton(
            footer,
            text="Annuler",
            fg_color=GRAY,
            hover_color="#475569",
            height=40,
            width=120,
            command=self.destroy,
        ).pack(side="left")

        ctk.CTkButton(
            footer,
            text="Enregistrer le Paiement",
            fg_color=SUCCESS,
            hover_color=SUCCESS_HOVER,
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._save,
        ).pack(side="right", fill="x", expand=True, padx=(12, 0))

    def _on_method_change(self, method: str) -> None:
        if method == "Chèque":
            self.check_frame.pack(fill="x", pady=(0, 10))
        else:
            self.check_frame.pack_forget()

    def _pick_photo(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Sélectionner une photo de preuve",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.bmp")],
        )
        if not file_path:
            return
        try:
            with Image.open(file_path) as img:
                img.verify()
        except Exception:
            show_error("Fichier invalide", "Le fichier sélectionné n'est pas une image valide (PNG, JPG, WEBP, BMP).")
            return
        try:
            rel = copy_file_to_data(
                file_path,
                "proofs",
                prefix=f"{self.payment['cabinet_number']}_{self.payment['period_year']}-{self.payment['period_month']:02d}",
                data_dir=self.db.data_dir,
            )
            self._temp_proofs.append(rel)
            self.proof_rel_path = rel
            self._refresh_photo_preview()
        except Exception as exc:
            show_error("Erreur", f"Impossible de copier la photo : {exc}")

    def _remove_photo(self) -> None:
        self.proof_rel_path = ""
        self._refresh_photo_preview()

    def _refresh_photo_preview(self) -> None:
        if not self.proof_rel_path:
            self.preview_label.configure(image=None, text="Aucune photo jointe")
            self.remove_photo_btn.configure(state="disabled")
            return
        full_path = resolve_data_path(self.proof_rel_path, self.db.data_dir)
        self.remove_photo_btn.configure(state="normal")
        if not full_path.exists():
            self.preview_label.configure(image=None, text=f"Photo introuvable : {self.proof_rel_path}")
            return
        try:
            with Image.open(full_path) as img:
                pil_img = img.copy()
            ratio = min(320 / pil_img.width, 160 / pil_img.height, 1.0)
            size = (max(1, int(pil_img.width * ratio)), max(1, int(pil_img.height * ratio)))
            ctk_img = ctk.CTkImage(light_image=pil_img, size=size)
            self._preview_img = ctk_img
            self.preview_label.configure(image=ctk_img, text="")
        except Exception:
            self.preview_label.configure(image=None, text=f"Fichier joint : {full_path.name}")

    def destroy(self) -> None:
        if not self._saved:
            for tmp_rel in self._temp_proofs:
                try:
                    p = resolve_data_path(tmp_rel, self.db.data_dir)
                    if p.exists():
                        p.unlink()
                except Exception:
                    pass
        super().destroy()

    def _save(self) -> None:
        try:
            raw_amt = self.amount_var.get().strip()
            if not raw_amt:
                raise ValueError("Veuillez saisir un montant (0.000 pour remettre à zéro).")
            amount_paid = parse_float(raw_amt)
            if amount_paid < 0:
                raise ValueError("Le montant ne peut pas être négatif.")
            notes = self.notes_box.get("1.0", "end").strip()
            self.db.record_payment(
                payment_id=self.payment_id,
                amount_paid=amount_paid,
                payment_method=self.method_var.get(),
                payment_date=self.date_var.get().strip(),
                check_number=self.check_num_var.get(),
                bank_name=self.bank_var.get(),
                proof_photo_path=self.proof_rel_path,
                moulahadhat=notes,
                due_date=self.due_date_var.get().strip(),
            )
            self._saved = True
            # Nettoyer les anciennes photos non retenues
            for cand in [self._orig_proof, *self._temp_proofs]:
                if cand and cand != self.proof_rel_path:
                    try:
                        old_p = resolve_data_path(cand, self.db.data_dir)
                        if old_p.exists():
                            old_p.unlink()
                    except Exception:
                        pass
            if self.on_saved:
                self.on_saved()
            show_info("Succès", "Paiement enregistré avec succès.")
            self.destroy()
        except Exception as exc:
            show_error("Erreur de saisie", str(exc))
