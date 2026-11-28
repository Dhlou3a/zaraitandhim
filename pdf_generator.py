"""Générateur de documents PDF A4 (Quittance de Loyer et Bilan Financier) avec fpdf2."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from utils import format_dt, month_name_fr


def _safe(text: Any) -> str:
    """Normalise le texte pour l'encodage latin-1 de Helvetica dans fpdf2."""
    if text is None:
        return ""
    s = str(text)
    replacements = {
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "—": "-",
        "–": "-",
        "…": "...",
        "\u00a0": " ",
        "€": "EUR",
    }
    for old, new in replacements.items():
        s = s.replace(old, new)
    return s.encode("latin-1", errors="replace").decode("latin-1")


def _fit_cell_text(pdf: FPDF, text: Any, max_width: float) -> str:
    """Tronque proprement un texte avec '...' pour qu'il tienne dans max_width mm."""
    s = _safe(text)
    if pdf.get_string_width(s) <= max_width:
        return s
    ellipsis = "..."
    while len(s) > 0 and pdf.get_string_width(s + ellipsis) > max_width:
        s = s[:-1]
    return s + ellipsis


class _BasePDF(FPDF):
    def footer(self) -> None:
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(
            0,
            10,
            _safe(f"DatlyLoyer - Document généré le {date.today().strftime('%d/%m/%Y')} - Page {self.page_no()}"),
            align="C",
        )


def generate_quittance_pdf(
    payment: dict[str, Any],
    settings: dict[str, Any],
    output_path: str | Path,
) -> Path:
    """Génère une quittance de loyer A4 en français."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    pdf = _BasePDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()

    # Bandeau d'en-tête
    pdf.set_fill_color(30, 58, 138)  # #1E3A8A
    pdf.rect(10, 10, 190, 26, "F")
    pdf.set_xy(15, 14)
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(120, 8, _safe("QUITTANCE DE LOYER"), new_x=XPos.RIGHT, new_y=YPos.TOP)

    pdf.set_font("Helvetica", "B", 11)
    period_label = f"{month_name_fr(int(payment['period_month']))} {payment['period_year']}"
    pdf.cell(60, 8, _safe(f"Période : {period_label}"), align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_x(15)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(120, 6, _safe(settings.get("building_name") or "DatlyLoyer"), new_x=XPos.RIGHT, new_y=YPos.TOP)
    pdf.cell(60, 6, _safe(f"Cabinet : {payment['cabinet_number']}"), align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_text_color(15, 23, 42)
    pdf.ln(12)

    # Blocs Bailleur & Locataire côte à côte
    y_start = pdf.get_y()
    pdf.set_fill_color(241, 245, 249)
    pdf.rect(10, y_start, 92, 36, "F")
    pdf.rect(108, y_start, 92, 36, "F")

    # Bailleur
    pdf.set_xy(14, y_start + 3)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(30, 58, 138)
    pdf.cell(84, 6, _safe("BAILLEUR / PROPRIÉTAIRE"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_x(14)
    pdf.cell(84, 6, _fit_cell_text(pdf, settings.get("owner_name") or "Propriétaire", 82), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_x(14)
    pdf.cell(84, 6, _fit_cell_text(pdf, settings.get("address") or "-", 82), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_x(14)
    pdf.cell(84, 6, _fit_cell_text(pdf, f"Tél : {settings.get('owner_phone') or '-'}", 82), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # Locataire
    pdf.set_xy(112, y_start + 3)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(30, 58, 138)
    pdf.cell(84, 6, _safe("LOCATAIRE / OCCUPANT"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_x(112)
    tenant_title = payment.get("business_name") or payment.get("full_name", "")
    pdf.cell(84, 6, _fit_cell_text(pdf, tenant_title, 82), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_x(112)
    if payment.get("business_name") and payment.get("full_name"):
        pdf.cell(84, 6, _fit_cell_text(pdf, f"Nom : {payment['full_name']}", 82), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    elif payment.get("phone"):
        pdf.cell(84, 6, _fit_cell_text(pdf, f"Tél : {payment['phone']}", 82), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_x(112)
    pdf.cell(
        84,
        6,
        _fit_cell_text(pdf, f"Cabinet : {payment['cabinet_number']}", 82),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    pdf.set_y(y_start + 44)

    # Détails du paiement
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(30, 58, 138)
    pdf.cell(0, 8, _safe("DÉTAIL DU RÈGLEMENT"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(15, 23, 42)

    expected = float(payment.get("amount_expected", 0.0))
    paid = float(payment.get("amount_paid", 0.0))
    remaining = max(0.0, round(expected - paid, 3))

    rows = [
        ("Numéro de Cabinet", payment["cabinet_number"]),
        ("Période concernée", period_label),
        ("Loyer Mensuel Attendu", format_dt(expected)),
        ("Montant Payé", format_dt(paid)),
        ("Reste à Payer", format_dt(remaining)),
        ("Statut du Paiement", payment.get("status", "-")),
        ("Date de Paiement", payment.get("payment_date") or "-"),
        ("Mode de Paiement", payment.get("payment_method") or "-"),
    ]
    if payment.get("payment_method") == "Chèque":
        rows.append(("Numéro de Chèque", payment.get("check_number") or "-"))
        rows.append(("Banque", payment.get("bank_name") or "-"))

    for idx, (label, val) in enumerate(rows):
        fill = idx % 2 == 0
        pdf.set_fill_color(248, 250, 252) if fill else pdf.set_fill_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(75, 9, _fit_cell_text(pdf, f"  {label}", 72), border=1, fill=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(115, 9, _fit_cell_text(pdf, f"  {val}", 112), border=1, fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # Moulahadhat
    notes = (payment.get("moulahadhat") or "").strip()
    if notes:
        pdf.ln(6)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(30, 58, 138)
        pdf.cell(0, 7, _safe("Moulahadhat / Observations :"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_text_color(15, 23, 42)
        pdf.set_font("Helvetica", "", 10)
        pdf.set_fill_color(254, 249, 195)
        pdf.multi_cell(190, 7, _safe(notes), border=1, fill=True)

    # Attestation & Signature
    pdf.ln(10)
    pdf.set_font("Helvetica", "", 10)
    attestation = (
        f"Je soussigné(e), {settings.get('owner_name') or 'le propriétaire'}, reconnais avoir reçu "
        f"la somme de {format_dt(paid)} au titre du loyer du cabinet {payment['cabinet_number']} "
        f"pour la période de {period_label}."
    )
    pdf.multi_cell(190, 6, _safe(attestation))

    pdf.ln(12)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(95, 7, _safe(f"Fait le : {date.today().strftime('%d/%m/%Y')}"), new_x=XPos.RIGHT, new_y=YPos.TOP)
    pdf.cell(95, 7, _safe("Signature et Cachet du Bailleur :"), align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.output(str(out))
    return out


def generate_bilan_pdf(
    summary: dict[str, Any],
    settings: dict[str, Any],
    output_path: str | Path,
) -> Path:
    """Génère un bilan financier annuel A4 en français."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    year = summary["year"]

    pdf = _BasePDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    # Header
    pdf.set_fill_color(30, 58, 138)
    pdf.rect(10, 10, 190, 24, "F")
    pdf.set_xy(15, 14)
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(130, 8, _safe(f"BILAN FINANCIER ANNUEL - {year}"), new_x=XPos.RIGHT, new_y=YPos.TOP)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(50, 8, _fit_cell_text(pdf, settings.get("building_name") or "DatlyLoyer", 48), align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_x(15)
    owner_info = f"Propriétaire : {settings.get('owner_name') or '-'}  |  Tél : {settings.get('owner_phone') or '-'}"
    pdf.cell(180, 6, _fit_cell_text(pdf, owner_info, 178), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_text_color(15, 23, 42)
    pdf.ln(10)

    # Tableau mensuel
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(30, 58, 138)
    pdf.cell(0, 8, _safe(f"1. RÉCAPITULATIF MENSUEL ({year})"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    headers = ["Mois", "Attendu", "Encaissé", "Impayés", "Dépenses", "Bénéfice Net"]
    widths = [30, 32, 32, 32, 32, 32]
    pdf.set_fill_color(30, 58, 138)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 9)
    for h, w in zip(headers, widths):
        pdf.cell(w, 8, _safe(h), border=1, fill=True, align="C")
    pdf.ln()

    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "", 8.5)
    for idx, row in enumerate(summary["monthly_rows"]):
        pdf.set_fill_color(248, 250, 252) if idx % 2 == 0 else pdf.set_fill_color(255, 255, 255)
        vals = [
            month_name_fr(row["month"]),
            format_dt(row["expected"]),
            format_dt(row["collected"]),
            format_dt(row["unpaid"]),
            format_dt(row["expenses"]),
            format_dt(row["net"]),
        ]
        for i, (v, w) in enumerate(zip(vals, widths)):
            align = "L" if i == 0 else "R"
            pdf.cell(w, 7, _safe(v), border=1, fill=True, align=align)
        pdf.ln()

    # Total annuel
    totals = summary["totals"]
    pdf.set_fill_color(226, 232, 240)
    pdf.set_font("Helvetica", "B", 8.5)
    tot_vals = [
        "TOTAL ANNUEL",
        format_dt(totals["expected"]),
        format_dt(totals["collected"]),
        format_dt(totals["unpaid"]),
        format_dt(totals["expenses"]),
        format_dt(totals["net"]),
    ]
    for i, (v, w) in enumerate(zip(tot_vals, widths)):
        align = "L" if i == 0 else "R"
        pdf.cell(w, 8, _safe(v), border=1, fill=True, align=align)
    pdf.ln(12)

    # Tableau par cabinet
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(30, 58, 138)
    pdf.cell(0, 8, _safe("2. PERFORMANCE PAR CABINET"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    c_headers = ["N° Cabinet", "Locataire Actuel", f"Encaissé {year}", f"Reste Dû {year}"]
    c_widths = [35, 85, 35, 35]
    pdf.set_fill_color(30, 58, 138)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 9)
    for h, w in zip(c_headers, c_widths):
        pdf.cell(w, 8, _safe(h), border=1, fill=True, align="C")
    pdf.ln()

    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "", 8.5)
    for idx, cab in enumerate(summary["cabinet_rows"]):
        pdf.set_fill_color(248, 250, 252) if idx % 2 == 0 else pdf.set_fill_color(255, 255, 255)
        vals = [
            cab["cabinet_number"],
            cab["current_tenant"] or "Vacant",
            format_dt(cab["year_collected"]),
            format_dt(cab["year_unpaid"]),
        ]
        for i, (v, w) in enumerate(zip(vals, c_widths)):
            align = "L" if i < 2 else "R"
            pdf.cell(w, 7, _fit_cell_text(pdf, v, w - 2), border=1, fill=True, align=align)
        pdf.ln()

    pdf.output(str(out))
    return out
