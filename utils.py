"""Utilitaires généraux pour DatlyLoyer."""

from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import date, datetime
from pathlib import Path

FRENCH_MONTHS = [
    "Janvier",
    "Février",
    "Mars",
    "Avril",
    "Mai",
    "Juin",
    "Juillet",
    "Août",
    "Septembre",
    "Octobre",
    "Novembre",
    "Décembre",
]

FLOOR_OPTIONS: list[tuple[str, int]] = [
    ("Sous-Sol 2", -2),
    ("Sous-Sol 1", -1),
    ("Rez-de-Chaussée", 0),
    ("1er Étage", 1),
    ("2ème Étage", 2),
    ("3ème Étage", 3),
    ("4ème Étage", 4),
    ("5ème Étage", 5),
    ("6ème Étage", 6),
    ("7ème Étage", 7),
    ("8ème Étage", 8),
    ("9ème Étage", 9),
    ("10ème Étage", 10),
]


def get_year_options() -> list[str]:
    """Retourne une liste dynamique d'années à vie (2020 -> +50 ans)."""
    max_year = max(2075, date.today().year + 50)
    return [str(y) for y in range(2020, max_year + 1)]


def floor_from_label(label: str) -> int:
    """Retourne le numéro d'étage entier à partir de son libellé."""
    for lbl, val in FLOOR_OPTIONS:
        if lbl == label:
            return val
    return 0

UNIT_STATUSES = ["Occupé", "Vacant", "Maintenance"]

PAYMENT_METHODS = ["Espèces", "Chèque", "Virement"]


def get_base_dir() -> Path:
    """Retourne le dossier racine de l'application (compatible PyInstaller)."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        if sys.platform == "darwin" and exe_dir.name == "MacOS" and exe_dir.parent.name == "Contents":
            return exe_dir.parent.parent.parent
        return exe_dir
    return Path(__file__).resolve().parent


def get_data_dir(base_dir: Path | None = None) -> Path:
    """Retourne le chemin du dossier ./data/."""
    root = base_dir if base_dir is not None else get_base_dir()
    return root / "data"


def ensure_data_dirs(data_dir: Path | None = None) -> dict[str, Path]:
    """Crée l'arborescence ./data/ et retourne les chemins des sous-dossiers."""
    d_dir = data_dir if data_dir is not None else get_data_dir()
    dirs = {
        "data": d_dir,
        "proofs": d_dir / "proofs",
        "documents": d_dir / "documents",
        "exports": d_dir / "exports",
        "backups": d_dir / "backups",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs


def format_dt(amount: float | int | None) -> str:
    """Formate un montant en Dinars Tunisiens à 3 décimales (ex: '1 250.000 DT')."""
    if amount is None:
        val = 0.0
    else:
        val = float(amount)
    if not math.isfinite(val):
        val = 0.0
    if abs(val) < 0.0005:
        val = 0.0
    sign = "-" if val < 0 else ""
    abs_val = abs(val)
    formatted = f"{abs_val:,.3f}".replace(",", " ")
    return f"{sign}{formatted} DT"


def parse_float(value: str | float | int | None, default: float = 0.0) -> float:
    """Convertit une saisie utilisateur (avec virgule ou espaces) en float fini."""
    if value is None:
        return default
    if isinstance(value, (int, float)):
        val = float(value)
        if not math.isfinite(val):
            raise ValueError("Montant invalide.")
        return val
    cleaned = re.sub(r"dt", "", str(value).strip(), flags=re.IGNORECASE)
    cleaned = cleaned.replace(" ", "").replace("\u00a0", "").replace(",", ".")
    if not cleaned:
        return default
    val = float(cleaned)
    if not math.isfinite(val):
        raise ValueError("Montant invalide.")
    return val


def month_name_fr(month: int) -> str:
    """Retourne le nom français d'un mois (1-12)."""
    if 1 <= month <= 12:
        return FRENCH_MONTHS[month - 1]
    return str(month)


def floor_label_fr(floor: int) -> str:
    """Retourne le libellé lisible d'un étage."""
    if floor == 0:
        return "Rez-de-Chaussée"
    if floor == 1:
        return "1er Étage"
    if floor < 0:
        return f"Sous-Sol {abs(floor)}"
    return f"{floor}ème Étage"


def compute_due_date(year: int, month: int, due_day: int) -> str:
    """Calcule la date d'échéance YYYY-MM-DD en gérant les mois courts."""
    day = max(1, min(int(due_day or 5), 28))
    return f"{year:04d}-{month:02d}-{day:02d}"


def validate_date_iso(date_str: str, field_name: str = "Date") -> str:
    """Valide qu'une date est bien au format AAAA-MM-JJ."""
    cleaned = (date_str or "").strip()
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError(f"{field_name} invalide ('{cleaned}'). Format attendu : AAAA-MM-JJ.") from exc
    return cleaned


def compute_payment_status(
    amount_expected: float,
    amount_paid: float,
    due_date_str: str,
    today_str: str | None = None,
) -> str:
    """Détermine le statut automatique d'un loyer."""
    expected = float(amount_expected or 0.0)
    paid = float(amount_paid or 0.0)
    if not math.isfinite(expected) or not math.isfinite(paid):
        raise ValueError("Montant invalide.")
    today = today_str or date.today().isoformat()

    if paid >= expected - 0.0005 and expected > 0:
        return "Payé"
    if expected <= 0 and paid >= 0:
        return "Payé"
    if paid > 0.0005:
        return "Partiel"
    if today > due_date_str:
        return "En Retard"
    return "Impayé"


def sanitize_filename(name: str) -> str:
    """Nettoie un nom de fichier pour Windows/macOS."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip())
    return cleaned.strip("_") or "fichier"


def escape_like(query: str) -> str:
    """Échappe les jokers SQL LIKE (%, _, \\) pour une recherche littérale."""
    return query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def copy_file_to_data(
    src_path: str | Path,
    target_subdir: str,
    prefix: str = "",
    data_dir: Path | None = None,
) -> str:
    """Copie un fichier dans ./data/<target_subdir>/ et retourne le chemin relatif à ./data/."""
    dirs = ensure_data_dirs(data_dir)
    src = Path(src_path)
    if not src.exists():
        raise FileNotFoundError(f"Fichier introuvable : {src}")

    dest_folder = dirs[target_subdir]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    safe_stem = sanitize_filename(src.stem)
    ext = src.suffix.lower()
    prefix_part = f"{sanitize_filename(prefix)}_" if prefix else ""
    dest_name = f"{prefix_part}{safe_stem}_{timestamp}{ext}"
    dest_path = dest_folder / dest_name
    shutil.copy2(src, dest_path)
    return f"{target_subdir}/{dest_name}"


def resolve_data_path(relative_path: str, data_dir: Path | None = None) -> Path:
    """Résout un chemin relatif à ./data/ en chemin absolu sécurisé (anti-traversée)."""
    d_dir = (data_dir if data_dir is not None else get_data_dir()).resolve()
    rel = Path(relative_path)
    if rel.is_absolute():
        raise ValueError("Chemin de fichier non autorisé (chemin absolu).")
    target = (d_dir / rel).resolve()
    if not target.is_relative_to(d_dir):
        raise ValueError("Chemin de fichier non autorisé en dehors de ./data/.")
    return target


def create_backup_zip(data_dir: Path | None = None) -> Path:
    """Crée une archive ZIP complète de ./data/ (hors ./data/backups/) dans ./data/backups/."""
    import sqlite3

    dirs = ensure_data_dirs(data_dir)
    d_dir = dirs["data"]
    backups_dir = dirs["backups"]
    timestamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    zip_path = backups_dir / f"Backup_DatlyLoyer_{timestamp}.zip"
    if zip_path.exists():
        zip_path = backups_dir / f"Backup_DatlyLoyer_{datetime.now().strftime('%Y-%m-%d_%H%M%S')}.zip"

    # Checkpoint WAL avant copie pour garantir une base SQLite cohérente
    for db_file in d_dir.glob("*.db"):
        try:
            conn = sqlite3.connect(str(db_file), timeout=10.0)
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            conn.close()
        except Exception:
            pass

    skip_names = {".DS_Store", "Thumbs.db"}
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, _, files in os.walk(d_dir):
            root_path = Path(root)
            if backups_dir in root_path.parents or root_path == backups_dir:
                continue
            for file in files:
                if file in skip_names or file.endswith(("-wal", "-shm")):
                    continue
                file_path = root_path / file
                arcname = file_path.relative_to(d_dir)
                zf.write(file_path, arcname)
    return zip_path


def open_file_in_os(path: str | Path) -> None:
    """Ouvre un fichier ou dossier avec l'application par défaut du système."""
    target = str(Path(path).resolve())
    if sys.platform.startswith("win"):
        os.startfile(target)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target])
