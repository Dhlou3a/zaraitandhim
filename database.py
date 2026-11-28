"""Gestionnaire SQLite pour DatlyLoyer."""

from __future__ import annotations

import math
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

from utils import (
    compute_due_date,
    compute_payment_status,
    ensure_data_dirs,
    escape_like,
    get_data_dir,
    validate_date_iso,
)


class DatabaseManager:
    """Gère la connexion SQLite et toutes les opérations métier."""

    def __init__(self, db_path: str | Path | None = None, data_dir: Path | None = None):
        if data_dir is not None:
            self.data_dir = Path(data_dir)
        elif db_path is not None:
            self.data_dir = Path(db_path).resolve().parent
        else:
            self.data_dir = get_data_dir()
        ensure_data_dirs(self.data_dir)
        self.db_path = Path(db_path) if db_path is not None else self.data_dir / "datlyloyer.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._last_overdue_date: str | None = None
        self.init_db()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Ouvre une connexion SQLite optimisée (cache 64MB, clés étrangères, timeout 30s)."""
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA cache_size = -64000;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        """Crée les tables vides si elles n'existent pas (0 donnée fictive)."""
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS building_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    building_name TEXT DEFAULT 'Mon Immeuble',
                    address TEXT DEFAULT '',
                    owner_name TEXT DEFAULT '',
                    owner_phone TEXT DEFAULT '',
                    default_due_day INTEGER DEFAULT 5
                );

                CREATE TABLE IF NOT EXISTS units (
                    cabinet_number TEXT PRIMARY KEY,
                    floor INTEGER NOT NULL,
                    category TEXT DEFAULT '',
                    surface_area REAL DEFAULT 0,
                    default_rent REAL DEFAULT 0,
                    due_day INTEGER DEFAULT 5,
                    status TEXT DEFAULT 'Vacant',
                    notes TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS tenants (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    full_name TEXT NOT NULL,
                    business_name TEXT DEFAULT '',
                    profession TEXT DEFAULT '',
                    phone TEXT DEFAULT '',
                    cin_number TEXT DEFAULT '',
                    moulahadhat TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS leases (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    cabinet_number TEXT NOT NULL REFERENCES units(cabinet_number) ON UPDATE CASCADE ON DELETE RESTRICT,
                    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
                    start_date TEXT NOT NULL,
                    end_date TEXT NOT NULL,
                    monthly_rent REAL NOT NULL,
                    annual_increase_rate REAL DEFAULT 0,
                    deposit_amount REAL DEFAULT 0,
                    deposit_paid INTEGER DEFAULT 0,
                    payment_due_day INTEGER DEFAULT 5,
                    is_active INTEGER DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS rent_payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lease_id INTEGER NOT NULL REFERENCES leases(id) ON DELETE CASCADE,
                    cabinet_number TEXT NOT NULL,
                    period_month INTEGER NOT NULL,
                    period_year INTEGER NOT NULL,
                    due_date TEXT NOT NULL,
                    amount_expected REAL NOT NULL,
                    amount_paid REAL DEFAULT 0,
                    status TEXT NOT NULL,
                    payment_method TEXT DEFAULT '',
                    check_number TEXT DEFAULT '',
                    bank_name TEXT DEFAULT '',
                    payment_date TEXT DEFAULT '',
                    proof_photo_path TEXT DEFAULT '',
                    moulahadhat TEXT DEFAULT '',
                    UNIQUE(lease_id, period_month, period_year)
                );

                CREATE TABLE IF NOT EXISTS expenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    cabinet_number TEXT DEFAULT '',
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    amount REAL NOT NULL,
                    expense_date TEXT NOT NULL,
                    notes TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    cabinet_number TEXT DEFAULT '',
                    tenant_id INTEGER NULL,
                    title TEXT NOT NULL,
                    doc_type TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    uploaded_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_payments_period ON rent_payments(period_year, period_month, status);
                CREATE INDEX IF NOT EXISTS idx_payments_overdue ON rent_payments(status, due_date);
                CREATE INDEX IF NOT EXISTS idx_payments_dates ON rent_payments(payment_date, due_date);
                CREATE INDEX IF NOT EXISTS idx_payments_cabinet ON rent_payments(cabinet_number);
                CREATE INDEX IF NOT EXISTS idx_leases_cabinet ON leases(cabinet_number, is_active);
                CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(expense_date, cabinet_number);
                CREATE INDEX IF NOT EXISTS idx_documents_cabinet ON documents(cabinet_number);
                """
            )
            # Migration douce si la colonne default_rent n'existe pas encore
            cols = {r[1] for r in conn.execute("PRAGMA table_info(units)").fetchall()}
            if "default_rent" not in cols:
                conn.execute("ALTER TABLE units ADD COLUMN default_rent REAL DEFAULT 0;")
            if "due_day" not in cols:
                conn.execute("ALTER TABLE units ADD COLUMN due_day INTEGER DEFAULT 5;")

    # ------------------------------------------------------------------
    # Building Settings
    # ------------------------------------------------------------------
    def get_building_settings(self) -> dict[str, Any]:
        """Retourne les réglages de l'immeuble (ou valeurs par défaut si table vide)."""
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM building_settings WHERE id = 1").fetchone()
            if row:
                return dict(row)
        return {
            "id": 1,
            "building_name": "Mon Immeuble",
            "address": "",
            "owner_name": "",
            "owner_phone": "",
            "default_due_day": 5,
        }

    def save_building_settings(
        self,
        building_name: str,
        address: str,
        owner_name: str,
        owner_phone: str,
        default_due_day: int,
    ) -> None:
        """Enregistre ou met à jour les réglages de l'immeuble."""
        due_day = max(1, min(int(default_due_day or 5), 28))
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO building_settings (id, building_name, address, owner_name, owner_phone, default_due_day)
                VALUES (1, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    building_name = excluded.building_name,
                    address = excluded.address,
                    owner_name = excluded.owner_name,
                    owner_phone = excluded.owner_phone,
                    default_due_day = excluded.default_due_day
                """,
                (
                    building_name.strip() or "Mon Immeuble",
                    address.strip(),
                    owner_name.strip(),
                    owner_phone.strip(),
                    due_day,
                ),
            )

    # ------------------------------------------------------------------
    # Units (Cabinets, Locaux & Appartements)
    # ------------------------------------------------------------------
    def add_unit(
        self,
        cabinet_number: str,
        floor: int,
        category: str = "",
        surface_area: float = 0.0,
        status: str = "Vacant",
        notes: str = "",
        default_rent: float = 0.0,
        due_day: int = 5,
    ) -> None:
        cab = cabinet_number.strip().upper()
        if not cab:
            raise ValueError("Le numéro de cabinet est obligatoire.")
        rent_val = float(default_rent or 0.0)
        if not math.isfinite(rent_val) or rent_val < 0:
            raise ValueError("Le loyer mensuel est invalide ou négatif.")
        surf_val = float(surface_area or 0.0)
        if not math.isfinite(surf_val) or surf_val < 0:
            raise ValueError("La surface est invalide ou négative.")
        d_day = max(1, min(int(due_day or 5), 28))
        with self.connect() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO units (cabinet_number, floor, category, surface_area, default_rent, due_day, status, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cab,
                        int(floor),
                        category.strip(),
                        surf_val,
                        rent_val,
                        d_day,
                        status,
                        notes.strip(),
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError(f"Le cabinet '{cab}' existe déjà.") from exc

    def update_unit(
        self,
        old_cabinet_number: str,
        new_cabinet_number: str,
        floor: int,
        category: str = "",
        surface_area: float = 0.0,
        status: str = "Vacant",
        notes: str = "",
        default_rent: float = 0.0,
        due_day: int = 5,
    ) -> None:
        new_cab = new_cabinet_number.strip().upper()
        if not new_cab:
            raise ValueError("Le numéro de cabinet est obligatoire.")
        rent_val = float(default_rent or 0.0)
        if not math.isfinite(rent_val) or rent_val < 0:
            raise ValueError("Le loyer mensuel est invalide ou négatif.")
        surf_val = float(surface_area or 0.0)
        if not math.isfinite(surf_val) or surf_val < 0:
            raise ValueError("La surface est invalide ou négative.")
        d_day = max(1, min(int(due_day or 5), 28))
        with self.connect() as conn:
            active_lease = conn.execute(
                "SELECT id, monthly_rent FROM leases WHERE cabinet_number = ? AND is_active = 1",
                (old_cabinet_number,),
            ).fetchone()
            if active_lease and status in ("Vacant", "Maintenance"):
                raise ValueError(
                    f"Impossible de passer {old_cabinet_number} en '{status}' : un bail actif existe. Utilisez 'Libérer le Cabinet' dans Locataires."
                )
            if not active_lease and status == "Occupé":
                raise ValueError(
                    f"Impossible de passer {old_cabinet_number} en 'Occupé' : aucun bail actif n'est rattaché. Attribuez un locataire dans Locataires."
                )
            if active_lease and rent_val <= 0:
                raise ValueError("Un cabinet occupé doit avoir un loyer mensuel supérieur à 0.")

            try:
                conn.execute(
                    """
                    UPDATE units
                    SET cabinet_number = ?, floor = ?, category = ?, surface_area = ?, default_rent = ?, due_day = ?, status = ?, notes = ?
                    WHERE cabinet_number = ?
                    """,
                    (
                        new_cab,
                        int(floor),
                        category.strip(),
                        surf_val,
                        rent_val,
                        d_day,
                        status,
                        notes.strip(),
                        old_cabinet_number,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError(f"Le cabinet '{new_cab}' existe déjà.") from exc
            conn.execute(
                "UPDATE leases SET payment_due_day = ? WHERE cabinet_number = ? AND is_active = 1",
                (d_day, new_cab),
            )
            if rent_val > 0:
                conn.execute(
                    "UPDATE leases SET monthly_rent = ? WHERE cabinet_number = ? AND is_active = 1",
                    (rent_val, new_cab),
                )
            # Synchroniser uniquement les échéances non payées du mois en cours ou futur (préserve l'historique Payé)
            if active_lease:
                today_dt = date.today()
                today_str = today_dt.isoformat()
                eff_rent = rent_val if rent_val > 0 else float(active_lease["monthly_rent"])
                pay_rows = conn.execute(
                    """
                    SELECT id, period_month, period_year, amount_paid
                    FROM rent_payments
                    WHERE lease_id = ?
                      AND status != 'Payé'
                      AND (period_year > ? OR (period_year = ? AND period_month >= ?))
                    """,
                    (active_lease["id"], today_dt.year, today_dt.year, today_dt.month),
                ).fetchall()
                for pr in pay_rows:
                    new_due = compute_due_date(int(pr["period_year"]), int(pr["period_month"]), d_day)
                    new_st = compute_payment_status(eff_rent, float(pr["amount_paid"]), new_due, today_str)
                    conn.execute(
                        "UPDATE rent_payments SET amount_expected = ?, due_date = ?, status = ? WHERE id = ?",
                        (eff_rent, new_due, new_st, pr["id"]),
                    )
            if new_cab != old_cabinet_number:
                conn.execute(
                    "UPDATE rent_payments SET cabinet_number = ? WHERE cabinet_number = ?",
                    (new_cab, old_cabinet_number),
                )
                conn.execute(
                    "UPDATE expenses SET cabinet_number = ? WHERE cabinet_number = ?",
                    (new_cab, old_cabinet_number),
                )
                conn.execute(
                    "UPDATE documents SET cabinet_number = ? WHERE cabinet_number = ?",
                    (new_cab, old_cabinet_number),
                )

    def delete_unit(self, cabinet_number: str) -> None:
        """Supprime un cabinet s'il n'a aucun bail (actif ou historique)."""
        with self.connect() as conn:
            active_count = conn.execute(
                "SELECT COUNT(*) FROM leases WHERE cabinet_number = ? AND is_active = 1",
                (cabinet_number,),
            ).fetchone()[0]
            if active_count > 0:
                raise ValueError(
                    f"Impossible de supprimer {cabinet_number} : un bail actif y est rattaché. Clôturez le bail d'abord."
                )
            total_leases = conn.execute(
                "SELECT COUNT(*) FROM leases WHERE cabinet_number = ?",
                (cabinet_number,),
            ).fetchone()[0]
            if total_leases > 0:
                raise ValueError(
                    f"Impossible de supprimer {cabinet_number} : ce cabinet possède un historique de baux."
                )
            doc_count = conn.execute(
                "SELECT COUNT(*) FROM documents WHERE cabinet_number = ?",
                (cabinet_number,),
            ).fetchone()[0]
            if doc_count > 0:
                raise ValueError(
                    f"Impossible de supprimer {cabinet_number} : des documents y sont rattachés."
                )
            exp_count = conn.execute(
                "SELECT COUNT(*) FROM expenses WHERE cabinet_number = ?",
                (cabinet_number,),
            ).fetchone()[0]
            if exp_count > 0:
                raise ValueError(
                    f"Impossible de supprimer {cabinet_number} : des dépenses y sont rattachées."
                )
            conn.execute("DELETE FROM units WHERE cabinet_number = ?", (cabinet_number,))

    def get_all_units(self, search: str = "") -> list[dict[str, Any]]:
        with self.connect() as conn:
            if search.strip():
                like = f"%{escape_like(search)}%"
                rows = conn.execute(
                    """
                    SELECT * FROM units
                    WHERE cabinet_number LIKE ? ESCAPE '\\' OR category LIKE ? ESCAPE '\\' OR notes LIKE ? ESCAPE '\\'
                    ORDER BY floor ASC, cabinet_number ASC
                    """,
                    (like, like, like),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM units ORDER BY floor ASC, cabinet_number ASC"
                ).fetchall()
            return [dict(r) for r in rows]

    def get_units_overview(self, search: str = "") -> list[dict[str, Any]]:
        """Retourne les cabinets avec leur locataire actuel et loyer mensuel actif."""
        with self.connect() as conn:
            where = ""
            params: list[Any] = []
            if search.strip():
                like = f"%{escape_like(search)}%"
                where = (
                    "WHERE u.cabinet_number LIKE ? ESCAPE '\\' OR u.category LIKE ? ESCAPE '\\' "
                    "OR u.notes LIKE ? ESCAPE '\\' OR t.full_name LIKE ? ESCAPE '\\' OR t.business_name LIKE ? ESCAPE '\\'"
                )
                params = [like, like, like, like, like]
            rows = conn.execute(
                f"""
                SELECT u.*,
                       COALESCE(NULLIF(t.business_name, ''), t.full_name, '') AS current_tenant,
                       t.full_name AS tenant_full_name,
                       COALESCE(NULLIF(l.monthly_rent, 0), u.default_rent, 0) AS current_rent
                FROM units u
                LEFT JOIN leases l ON l.cabinet_number = u.cabinet_number AND l.is_active = 1
                LEFT JOIN tenants t ON t.id = l.tenant_id
                {where}
                ORDER BY u.floor ASC, u.cabinet_number ASC
                """,
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def get_vacant_units(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM units WHERE status = 'Vacant' ORDER BY floor ASC, cabinet_number ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_unit_by_number(self, cabinet_number: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM units WHERE cabinet_number = ?",
                (cabinet_number.strip().upper(),),
            ).fetchone()
            return dict(row) if row else None

    # ------------------------------------------------------------------
    # Tenants (Locataires & Professionnels)
    # ------------------------------------------------------------------
    def add_tenant(
        self,
        full_name: str,
        business_name: str = "",
        profession: str = "",
        phone: str = "",
        cin_number: str = "",
        moulahadhat: str = "",
    ) -> int:
        if not full_name.strip():
            raise ValueError("Le nom complet du locataire est obligatoire.")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO tenants (full_name, business_name, profession, phone, cin_number, moulahadhat, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    full_name.strip(),
                    business_name.strip(),
                    profession.strip(),
                    phone.strip(),
                    cin_number.strip(),
                    moulahadhat.strip(),
                    now_str,
                ),
            )
            return int(cur.lastrowid)

    def update_tenant(
        self,
        tenant_id: int,
        full_name: str,
        business_name: str = "",
        profession: str = "",
        phone: str = "",
        cin_number: str = "",
        moulahadhat: str = "",
    ) -> None:
        if not full_name.strip():
            raise ValueError("Le nom complet du locataire est obligatoire.")
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE tenants
                SET full_name = ?, business_name = ?, profession = ?, phone = ?, cin_number = ?, moulahadhat = ?
                WHERE id = ?
                """,
                (
                    full_name.strip(),
                    business_name.strip(),
                    profession.strip(),
                    phone.strip(),
                    cin_number.strip(),
                    moulahadhat.strip(),
                    tenant_id,
                ),
            )

    def update_tenant_moulahadhat(self, tenant_id: int, moulahadhat: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE tenants SET moulahadhat = ? WHERE id = ?",
                (moulahadhat.strip(), tenant_id),
            )

    def delete_tenant(self, tenant_id: int) -> None:
        with self.connect() as conn:
            lease_count = conn.execute(
                "SELECT COUNT(*) FROM leases WHERE tenant_id = ?",
                (tenant_id,),
            ).fetchone()[0]
            if lease_count > 0:
                raise ValueError(
                    "Impossible de supprimer ce locataire : il est lié à un ou plusieurs contrats de bail."
                )
            doc_count = conn.execute(
                "SELECT COUNT(*) FROM documents WHERE tenant_id = ?",
                (tenant_id,),
            ).fetchone()[0]
            if doc_count > 0:
                raise ValueError(
                    "Impossible de supprimer ce locataire : des documents y sont rattachés."
                )
            conn.execute("DELETE FROM tenants WHERE id = ?", (tenant_id,))

    def get_all_tenants(self, search: str = "") -> list[dict[str, Any]]:
        with self.connect() as conn:
            where = ""
            params: list[Any] = []
            if search.strip():
                like = f"%{escape_like(search)}%"
                where = (
                    "WHERE t.full_name LIKE ? ESCAPE '\\' OR t.business_name LIKE ? ESCAPE '\\' "
                    "OR t.profession LIKE ? ESCAPE '\\' OR t.phone LIKE ? ESCAPE '\\' OR t.cin_number LIKE ? ESCAPE '\\' "
                    "OR l.cabinet_number LIKE ? ESCAPE '\\'"
                )
                params = [like, like, like, like, like, like]
            rows = conn.execute(
                f"""
                SELECT t.*, COALESCE(GROUP_CONCAT(l.cabinet_number, ', '), '') AS active_cabinet
                FROM tenants t
                LEFT JOIN leases l ON l.tenant_id = t.id AND l.is_active = 1
                {where}
                GROUP BY t.id
                ORDER BY t.full_name ASC
                """,
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def get_tenant_by_id(self, tenant_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT t.*, COALESCE(GROUP_CONCAT(l.cabinet_number, ', '), '') AS active_cabinet
                FROM tenants t
                LEFT JOIN leases l ON l.tenant_id = t.id AND l.is_active = 1
                WHERE t.id = ?
                GROUP BY t.id
                """,
                (int(tenant_id),),
            ).fetchone()
            return dict(row) if row else None

    # ------------------------------------------------------------------
    # Leases (Contrats de Bail)
    # ------------------------------------------------------------------
    def create_lease(
        self,
        cabinet_number: str,
        tenant_id: int,
        start_date: str,
        end_date: str,
        monthly_rent: float,
        annual_increase_rate: float = 0.0,
        deposit_amount: float = 0.0,
        deposit_paid: bool = False,
        payment_due_day: int = 5,
        generate_current_month: bool = False,
    ) -> int:
        rent_val = float(monthly_rent)
        if not math.isfinite(rent_val) or rent_val <= 0:
            raise ValueError("Le loyer mensuel doit être supérieur à 0.")
        start_clean = validate_date_iso(start_date, "Date de début")
        end_clean = validate_date_iso(end_date, "Date de fin")
        if end_clean < start_clean:
            raise ValueError("La date de fin doit être postérieure ou égale à la date de début.")
        inc_rate = float(annual_increase_rate or 0.0)
        if not math.isfinite(inc_rate) or inc_rate < 0:
            raise ValueError("Le taux d'augmentation annuelle est invalide ou négatif.")
        dep_amt = float(deposit_amount or 0.0)
        if not math.isfinite(dep_amt) or dep_amt < 0:
            raise ValueError("Le montant de la caution est invalide ou négatif.")
        due_day = max(1, min(int(payment_due_day or 5), 28))
        with self.connect() as conn:
            unit_row = conn.execute(
                "SELECT status FROM units WHERE cabinet_number = ?",
                (cabinet_number,),
            ).fetchone()
            if not unit_row:
                raise ValueError(f"Le cabinet {cabinet_number} est introuvable.")
            if unit_row["status"] == "Maintenance":
                raise ValueError(f"Le cabinet {cabinet_number} est en Maintenance.")
            existing_active = conn.execute(
                "SELECT id FROM leases WHERE cabinet_number = ? AND is_active = 1",
                (cabinet_number,),
            ).fetchone()
            if existing_active:
                raise ValueError(f"Le cabinet {cabinet_number} possède déjà un bail actif.")

            cur = conn.execute(
                """
                INSERT INTO leases (
                    cabinet_number, tenant_id, start_date, end_date, monthly_rent,
                    annual_increase_rate, deposit_amount, deposit_paid, payment_due_day, is_active
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    cabinet_number,
                    int(tenant_id),
                    start_clean,
                    end_clean,
                    rent_val,
                    inc_rate,
                    dep_amt,
                    1 if deposit_paid else 0,
                    due_day,
                ),
            )
            lease_id = int(cur.lastrowid)
            conn.execute(
                "UPDATE units SET status = 'Occupé' WHERE cabinet_number = ?",
                (cabinet_number,),
            )
            if generate_current_month:
                today = date.today()
                today_str = today.isoformat()
                due_d = compute_due_date(today.year, today.month, due_day)
                st = compute_payment_status(rent_val, 0.0, due_d, today_str)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO rent_payments (
                        lease_id, cabinet_number, period_month, period_year,
                        due_date, amount_expected, amount_paid, status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (lease_id, cabinet_number, today.month, today.year, due_d, rent_val, st),
                )
                self._last_overdue_date = None
        return lease_id

    def create_tenant_with_optional_lease(
        self,
        full_name: str,
        phone: str = "",
        cin_number: str = "",
        moulahadhat: str = "",
        cabinet_number: str = "",
        monthly_rent: float = 0.0,
        due_day: int = 5,
    ) -> int:
        """Crée un locataire et son bail éventuel dans une seule transaction atomique."""
        if not full_name.strip():
            raise ValueError("Le nom complet du locataire est obligatoire.")
        cab = cabinet_number.strip().upper()
        if cab:
            rent_val = float(monthly_rent or 0.0)
            if not math.isfinite(rent_val) or rent_val <= 0:
                raise ValueError("Veuillez saisir un loyer mensuel (DT) supérieur à 0 pour le cabinet choisi.")

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO tenants (full_name, business_name, profession, phone, cin_number, moulahadhat, created_at)
                VALUES (?, '', '', ?, ?, ?, ?)
                """,
                (full_name.strip(), phone.strip(), cin_number.strip(), moulahadhat.strip(), now_str),
            )
            tenant_id = int(cur.lastrowid)
            if cab:
                existing_active = conn.execute(
                    "SELECT id FROM leases WHERE cabinet_number = ? AND is_active = 1",
                    (cab,),
                ).fetchone()
                if existing_active:
                    raise ValueError(f"Le cabinet {cab} possède déjà un bail actif.")
                today = date.today()
                start_clean = today.isoformat()
                end_clean = date(today.year + 1, today.month, min(today.day, 28)).isoformat()
                d_day = max(1, min(int(due_day or 5), 28))
                l_cur = conn.execute(
                    """
                    INSERT INTO leases (
                        cabinet_number, tenant_id, start_date, end_date, monthly_rent,
                        annual_increase_rate, deposit_amount, deposit_paid, payment_due_day, is_active
                    )
                    VALUES (?, ?, ?, ?, ?, 0, 0, 0, ?, 1)
                    """,
                    (cab, tenant_id, start_clean, end_clean, rent_val, d_day),
                )
                lease_id = int(l_cur.lastrowid)
                conn.execute("UPDATE units SET status = 'Occupé' WHERE cabinet_number = ?", (cab,))
                due_d = compute_due_date(today.year, today.month, d_day)
                st = compute_payment_status(rent_val, 0.0, due_d, start_clean)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO rent_payments (
                        lease_id, cabinet_number, period_month, period_year,
                        due_date, amount_expected, amount_paid, status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (lease_id, cab, today.month, today.year, due_d, rent_val, st),
                )
                self._last_overdue_date = None
            return tenant_id

    def update_tenant_with_optional_lease(
        self,
        tenant_id: int,
        full_name: str,
        phone: str = "",
        cin_number: str = "",
        moulahadhat: str = "",
        cabinet_number: str = "",
        monthly_rent: float = 0.0,
        due_day: int = 5,
    ) -> None:
        """Met à jour un locataire et attribue éventuellement un cabinet dans une transaction atomique."""
        if not full_name.strip():
            raise ValueError("Le nom complet du locataire est obligatoire.")
        cab = cabinet_number.strip().upper()
        rent_val = 0.0
        if cab:
            rent_val = float(monthly_rent or 0.0)
            if not math.isfinite(rent_val) or rent_val <= 0:
                raise ValueError("Veuillez saisir un loyer mensuel (DT) supérieur à 0 pour le cabinet choisi.")

        with self.connect() as conn:
            conn.execute(
                """
                UPDATE tenants
                SET full_name = ?, phone = ?, cin_number = ?, moulahadhat = ?
                WHERE id = ?
                """,
                (full_name.strip(), phone.strip(), cin_number.strip(), moulahadhat.strip(), int(tenant_id)),
            )
            if cab:
                existing_active = conn.execute(
                    "SELECT id FROM leases WHERE cabinet_number = ? AND is_active = 1",
                    (cab,),
                ).fetchone()
                if existing_active:
                    raise ValueError(f"Le cabinet {cab} possède déjà un bail actif.")
                today = date.today()
                start_clean = today.isoformat()
                end_clean = date(today.year + 1, today.month, min(today.day, 28)).isoformat()
                d_day = max(1, min(int(due_day or 5), 28))
                l_cur = conn.execute(
                    """
                    INSERT INTO leases (
                        cabinet_number, tenant_id, start_date, end_date, monthly_rent,
                        annual_increase_rate, deposit_amount, deposit_paid, payment_due_day, is_active
                    )
                    VALUES (?, ?, ?, ?, ?, 0, 0, 0, ?, 1)
                    """,
                    (cab, int(tenant_id), start_clean, end_clean, rent_val, d_day),
                )
                lease_id = int(l_cur.lastrowid)
                conn.execute("UPDATE units SET status = 'Occupé' WHERE cabinet_number = ?", (cab,))
                due_d = compute_due_date(today.year, today.month, d_day)
                st = compute_payment_status(rent_val, 0.0, due_d, start_clean)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO rent_payments (
                        lease_id, cabinet_number, period_month, period_year,
                        due_date, amount_expected, amount_paid, status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (lease_id, cab, today.month, today.year, due_d, rent_val, st),
                )
                self._last_overdue_date = None

    def get_all_leases(self, active_only: bool = False) -> list[dict[str, Any]]:
        where = "WHERE l.is_active = 1" if active_only else ""
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT l.*, t.full_name, t.business_name, t.profession, t.phone, t.moulahadhat AS tenant_moulahadhat,
                       u.floor, u.category
                FROM leases l
                JOIN tenants t ON t.id = l.tenant_id
                JOIN units u ON u.cabinet_number = l.cabinet_number
                {where}
                ORDER BY l.is_active DESC, l.cabinet_number ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def apply_annual_increase(self, lease_id: int) -> float:
        """Applique le taux d'augmentation annuelle du bail au loyer mensuel."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT monthly_rent, annual_increase_rate, is_active FROM leases WHERE id = ?",
                (lease_id,),
            ).fetchone()
            if not row:
                raise ValueError("Contrat de bail introuvable.")
            if not row["is_active"]:
                raise ValueError("Impossible d'augmenter un bail clôturé.")
            rate = float(row["annual_increase_rate"] or 0.0)
            if rate <= 0:
                raise ValueError("Le taux d'augmentation annuelle de ce bail est de 0%.")
            new_rent = round(float(row["monthly_rent"]) * (1.0 + rate / 100.0), 3)
            conn.execute(
                "UPDATE leases SET monthly_rent = ? WHERE id = ?",
                (new_rent, lease_id),
            )
            return new_rent

    def close_lease(self, lease_id: int) -> None:
        """Clôture un bail actif et remet le cabinet à Vacant."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT cabinet_number FROM leases WHERE id = ?",
                (lease_id,),
            ).fetchone()
            if not row:
                raise ValueError("Contrat de bail introuvable.")
            conn.execute("UPDATE leases SET is_active = 0 WHERE id = ?", (lease_id,))
            conn.execute(
                "UPDATE units SET status = 'Vacant' WHERE cabinet_number = ?",
                (row["cabinet_number"],),
            )

    # ------------------------------------------------------------------
    # Rent Payments (Suivi des Loyers Mensuels)
    # ------------------------------------------------------------------
    def _refresh_overdue_in_conn(self, conn: sqlite3.Connection, today_str: str | None = None, force: bool = False) -> None:
        today = today_str or date.today().isoformat()
        if not force and self._last_overdue_date == today:
            return
        conn.execute(
            """
            UPDATE rent_payments
            SET status = 'En Retard'
            WHERE status = 'Impayé' AND due_date < ? AND amount_paid <= 0.0005
            """,
            (today,),
        )
        self._last_overdue_date = today

    def refresh_overdue_statuses(self, today_str: str | None = None) -> None:
        """Met à jour automatiquement les loyers 'Impayé' dont l'échéance est dépassée vers 'En Retard'."""
        with self.connect() as conn:
            self._refresh_overdue_in_conn(conn, today_str, force=True)

    def generate_monthly_rents(self, month: int, year: int, today_str: str | None = None) -> int:
        """Génère les échéances de loyer pour tous les baux actifs (sans doublon)."""
        created = 0
        today = today_str or date.today().isoformat()
        period_ym = f"{int(year):04d}-{int(month):02d}"
        with self.connect() as conn:
            active_leases = conn.execute(
                "SELECT id, cabinet_number, monthly_rent, payment_due_day, start_date FROM leases WHERE is_active = 1"
            ).fetchall()
            for lease in active_leases:
                if str(lease["start_date"])[:7] > period_ym:
                    continue
                due_date = compute_due_date(year, month, lease["payment_due_day"])
                status = compute_payment_status(lease["monthly_rent"], 0.0, due_date, today)
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO rent_payments (
                        lease_id, cabinet_number, period_month, period_year,
                        due_date, amount_expected, amount_paid, status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (
                        lease["id"],
                        lease["cabinet_number"],
                        int(month),
                        int(year),
                        due_date,
                        float(lease["monthly_rent"]),
                        status,
                    ),
                )
                if cur.rowcount > 0:
                    created += 1
        if created > 0:
            self._last_overdue_date = None
        return created

    def record_payment(
        self,
        payment_id: int,
        amount_paid: float,
        payment_method: str,
        payment_date: str,
        check_number: str = "",
        bank_name: str = "",
        proof_photo_path: str | None = None,
        moulahadhat: str = "",
        today_str: str | None = None,
        due_date: str | None = None,
    ) -> dict[str, Any]:
        """Enregistre ou modifie un paiement et recalcule son statut."""
        raw_paid = float(amount_paid or 0.0)
        if not math.isfinite(raw_paid) or raw_paid < 0:
            raise ValueError("Le montant payé est invalide ou négatif.")
        paid = round(raw_paid, 3)
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM rent_payments WHERE id = ?",
                (payment_id,),
            ).fetchone()
            if not row:
                raise ValueError("Paiement introuvable.")

            eff_due = validate_date_iso(due_date, "Date limite") if due_date else row["due_date"]
            new_status = compute_payment_status(
                row["amount_expected"], paid, eff_due, today_str
            )
            photo = row["proof_photo_path"] if proof_photo_path is None else proof_photo_path
            method = payment_method.strip() if paid > 0 else ""
            if paid > 0 and not method:
                raise ValueError("Veuillez sélectionner un mode de paiement.")
            p_date = validate_date_iso(payment_date, "Date de paiement") if paid > 0 else ""

            conn.execute(
                """
                UPDATE rent_payments
                SET due_date = ?, amount_paid = ?, status = ?, payment_method = ?,
                    check_number = ?, bank_name = ?, payment_date = ?,
                    proof_photo_path = ?, moulahadhat = ?
                WHERE id = ?
                """,
                (
                    eff_due,
                    paid,
                    new_status,
                    method,
                    check_number.strip() if method == "Chèque" else "",
                    bank_name.strip() if method == "Chèque" else "",
                    p_date,
                    photo,
                    moulahadhat.strip(),
                    payment_id,
                ),
            )
            updated = conn.execute(
                "SELECT * FROM rent_payments WHERE id = ?", (payment_id,)
            ).fetchone()
            if due_date:
                self._last_overdue_date = None
            return dict(updated)

    def get_payment_by_id(self, payment_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT rp.*, t.full_name, t.business_name, t.profession, t.phone, t.cin_number,
                       t.moulahadhat AS tenant_moulahadhat, u.floor, u.category
                FROM rent_payments rp
                JOIN leases l ON l.id = rp.lease_id
                JOIN tenants t ON t.id = l.tenant_id
                JOIN units u ON u.cabinet_number = rp.cabinet_number
                WHERE rp.id = ?
                """,
                (payment_id,),
            ).fetchone()
            return dict(row) if row else None

    def get_payments(
        self,
        month: int | None = None,
        year: int | None = None,
        status: str = "Tous",
        search: str = "",
        exact_date: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if exact_date:
            clauses.append("(rp.payment_date = ? OR rp.due_date = ?)")
            params.extend([exact_date, exact_date])
        else:
            if month is not None:
                clauses.append("rp.period_month = ?")
                params.append(int(month))
            if year is not None:
                clauses.append("rp.period_year = ?")
                params.append(int(year))
        if status and status != "Tous":
            clauses.append("rp.status = ?")
            params.append(status)
        if search.strip():
            like = f"%{escape_like(search)}%"
            clauses.append(
                "(rp.cabinet_number LIKE ? ESCAPE '\\' OR t.full_name LIKE ? ESCAPE '\\' OR t.business_name LIKE ? ESCAPE '\\')"
            )
            params.extend([like, like, like])

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        limit_sql = ""
        if limit is not None and int(limit) > 0:
            limit_sql = "LIMIT ?"
            params.append(int(limit))
        with self.connect() as conn:
            self._refresh_overdue_in_conn(conn)
            rows = conn.execute(
                f"""
                SELECT rp.*, t.full_name, t.business_name, t.profession, t.phone,
                       t.moulahadhat AS tenant_moulahadhat, u.floor, u.category
                FROM rent_payments rp
                JOIN leases l ON l.id = rp.lease_id
                JOIN tenants t ON t.id = l.tenant_id
                JOIN units u ON u.cabinet_number = rp.cabinet_number
                {where}
                ORDER BY rp.period_year DESC, rp.period_month DESC, u.floor ASC, rp.cabinet_number ASC
                {limit_sql}
                """,
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Dashboard & Floor Plan
    # ------------------------------------------------------------------
    def get_dashboard_data(self, month: int, year: int) -> dict[str, Any]:
        """Retourne les KPIs financiers et la carte étage par étage pour un mois/année."""
        with self.connect() as conn:
            self._refresh_overdue_in_conn(conn)
            # KPIs du mois
            month_row = conn.execute(
                """
                SELECT
                    COALESCE(SUM(amount_expected), 0) AS expected_month,
                    COALESCE(SUM(amount_paid), 0) AS collected_month,
                    COALESCE(SUM(CASE WHEN amount_expected > amount_paid THEN amount_expected - amount_paid ELSE 0 END), 0) AS remaining_month
                FROM rent_payments
                WHERE period_month = ? AND period_year = ?
                """,
                (int(month), int(year)),
            ).fetchone()
            expected_month = float(month_row["expected_month"])
            collected_month = float(month_row["collected_month"])
            remaining_month = max(0.0, round(float(month_row["remaining_month"]), 3))

            month_prefix = f"{int(year):04d}-{int(month):02d}-%"
            exp_month_row = conn.execute(
                "SELECT COALESCE(SUM(amount), 0) AS expenses_month FROM expenses WHERE expense_date LIKE ?",
                (month_prefix,),
            ).fetchone()
            expenses_month = float(exp_month_row["expenses_month"])
            net_month = round(collected_month - expenses_month, 3)

            # Cumulé global (tout l'historique)
            global_row = conn.execute(
                """
                SELECT
                    COALESCE(SUM(amount_expected), 0) AS total_expected,
                    COALESCE(SUM(amount_paid), 0) AS total_collected,
                    COALESCE(SUM(CASE WHEN amount_expected > amount_paid THEN amount_expected - amount_paid ELSE 0 END), 0) AS total_unpaid
                FROM rent_payments
                """
            ).fetchone()
            total_collected_all = float(global_row["total_collected"])
            total_unpaid_all = max(0.0, round(float(global_row["total_unpaid"]), 3))

            # Liste des cabinets avec bail actif et paiement du mois
            units_rows = conn.execute(
                """
                SELECT
                    u.cabinet_number, u.floor, u.category, u.surface_area, u.default_rent, u.status AS unit_status, u.notes,
                    l.id AS lease_id, l.monthly_rent, l.payment_due_day,
                    t.id AS tenant_id, t.full_name, t.business_name, t.profession, t.moulahadhat AS tenant_moulahadhat,
                    rp.id AS payment_id, rp.amount_expected, rp.amount_paid, rp.status AS payment_status,
                    rp.proof_photo_path, rp.moulahadhat AS payment_moulahadhat, rp.due_date
                FROM units u
                LEFT JOIN leases l ON l.cabinet_number = u.cabinet_number AND l.is_active = 1
                LEFT JOIN tenants t ON t.id = l.tenant_id
                LEFT JOIN rent_payments rp ON rp.lease_id = l.id AND rp.period_month = ? AND rp.period_year = ?
                ORDER BY u.floor ASC, u.cabinet_number ASC
                """,
                (int(month), int(year)),
            ).fetchall()

            return {
                "expected_month": expected_month,
                "collected_month": collected_month,
                "remaining_month": remaining_month,
                "expenses_month": expenses_month,
                "net_month": net_month,
                "total_collected_all": total_collected_all,
                "total_unpaid_all": total_unpaid_all,
                "units": [dict(r) for r in units_rows],
            }

    # ------------------------------------------------------------------
    # Cabinet Full History (Écran 3)
    # ------------------------------------------------------------------
    def get_cabinet_history(self, cabinet_number: str) -> dict[str, Any]:
        """Retourne l'historique complet d'un cabinet (paiements, baux, dépenses, totaux)."""
        with self.connect() as conn:
            self._refresh_overdue_in_conn(conn)
            unit_row = conn.execute(
                "SELECT * FROM units WHERE cabinet_number = ?",
                (cabinet_number,),
            ).fetchone()
            if not unit_row:
                return {}

            payments = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT rp.*, t.full_name, t.business_name
                    FROM rent_payments rp
                    JOIN leases l ON l.id = rp.lease_id
                    JOIN tenants t ON t.id = l.tenant_id
                    WHERE rp.cabinet_number = ?
                    ORDER BY rp.period_year DESC, rp.period_month DESC
                    """,
                    (cabinet_number,),
                ).fetchall()
            ]

            leases = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT l.*, t.full_name, t.business_name, t.profession, t.phone, t.moulahadhat
                    FROM leases l
                    JOIN tenants t ON t.id = l.tenant_id
                    WHERE l.cabinet_number = ?
                    ORDER BY l.is_active DESC, l.start_date DESC
                    """,
                    (cabinet_number,),
                ).fetchall()
            ]

            expenses = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT * FROM expenses
                    WHERE cabinet_number = ?
                    ORDER BY expense_date DESC, id DESC
                    """,
                    (cabinet_number,),
                ).fetchall()
            ]

            totals = conn.execute(
                """
                SELECT
                    COALESCE(SUM(amount_expected), 0) AS expected_total,
                    COALESCE(SUM(amount_paid), 0) AS collected_total,
                    COALESCE(SUM(CASE WHEN amount_expected > amount_paid THEN amount_expected - amount_paid ELSE 0 END), 0) AS unpaid_total
                FROM rent_payments
                WHERE cabinet_number = ?
                """,
                (cabinet_number,),
            ).fetchone()

            collected_total = float(totals["collected_total"])
            unpaid_total = max(0.0, round(float(totals["unpaid_total"]), 3))
            distinct_tenants = len({l["tenant_id"] for l in leases})

            return {
                "unit": dict(unit_row),
                "payments": payments,
                "leases": leases,
                "expenses": expenses,
                "collected_total": collected_total,
                "unpaid_total": unpaid_total,
                "tenant_count": distinct_tenants,
            }

    # ------------------------------------------------------------------
    # Expenses & Financial Summary (Écran 5)
    # ------------------------------------------------------------------
    def add_expense(
        self,
        title: str,
        category: str,
        amount: float,
        expense_date: str,
        cabinet_number: str = "",
        notes: str = "",
    ) -> int:
        if not title.strip():
            raise ValueError("Le titre de la dépense est obligatoire.")
        exp_amt = float(amount)
        if not math.isfinite(exp_amt) or exp_amt <= 0:
            raise ValueError("Le montant de la dépense doit être supérieur à 0.")
        clean_date = validate_date_iso(expense_date, "Date de dépense")
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO expenses (cabinet_number, title, category, amount, expense_date, notes)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    cabinet_number.strip(),
                    title.strip(),
                    category.strip(),
                    exp_amt,
                    clean_date,
                    notes.strip(),
                ),
            )
            return int(cur.lastrowid)

    def delete_expense(self, expense_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))

    def get_expenses(self, year: int | None = None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if year is not None:
                rows = conn.execute(
                    "SELECT * FROM expenses WHERE expense_date LIKE ? ORDER BY expense_date DESC, id DESC",
                    (f"{int(year):04d}-%",),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM expenses ORDER BY expense_date DESC, id DESC"
                ).fetchall()
            return [dict(r) for r in rows]

    def get_annual_financial_summary(self, year: int) -> dict[str, Any]:
        """Retourne le bilan mois par mois et par cabinet pour une année donnée (requêtes agrégées rapides)."""
        monthly_rows = []
        total_expected = 0.0
        total_collected = 0.0
        total_unpaid = 0.0
        total_expenses = 0.0

        with self.connect() as conn:
            self._refresh_overdue_in_conn(conn)
            pay_by_month = {
                int(r["period_month"]): (float(r["exp_m"]), float(r["col_m"]), float(r["unp_m"]))
                for r in conn.execute(
                    """
                    SELECT period_month,
                           COALESCE(SUM(amount_expected), 0) AS exp_m,
                           COALESCE(SUM(amount_paid), 0) AS col_m,
                           COALESCE(SUM(CASE WHEN amount_expected > amount_paid THEN amount_expected - amount_paid ELSE 0 END), 0) AS unp_m
                    FROM rent_payments
                    WHERE period_year = ?
                    GROUP BY period_month
                    """,
                    (int(year),),
                ).fetchall()
            }
            exp_by_month = {
                int(r["m"]): float(r["deps_m"])
                for r in conn.execute(
                    """
                    SELECT CAST(substr(expense_date, 6, 2) AS INTEGER) AS m,
                           COALESCE(SUM(amount), 0) AS deps_m
                    FROM expenses
                    WHERE expense_date LIKE ?
                    GROUP BY m
                    """,
                    (f"{int(year):04d}-%",),
                ).fetchall()
            }

            for m in range(1, 13):
                exp_m, col_m, unp_m = pay_by_month.get(m, (0.0, 0.0, 0.0))
                unpaid_m = max(0.0, round(unp_m, 3))
                deps_m = exp_by_month.get(m, 0.0)
                net_m = round(col_m - deps_m, 3)

                monthly_rows.append(
                    {
                        "month": m,
                        "expected": exp_m,
                        "collected": col_m,
                        "unpaid": unpaid_m,
                        "expenses": deps_m,
                        "net": net_m,
                    }
                )
                total_expected += exp_m
                total_collected += col_m
                total_unpaid += unpaid_m
                total_expenses += deps_m

            cabinet_rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT
                        u.cabinet_number,
                        u.category,
                        u.status,
                        COALESCE(NULLIF(t.business_name, ''), t.full_name, 'Vacant') AS current_tenant,
                        t.full_name AS tenant_full_name,
                        COALESCE(SUM(CASE WHEN rp.period_year = ? THEN rp.amount_paid ELSE 0 END), 0) AS year_collected,
                        COALESCE(SUM(CASE WHEN rp.period_year = ? AND rp.amount_expected > rp.amount_paid THEN rp.amount_expected - rp.amount_paid ELSE 0 END), 0) AS year_unpaid,
                        COALESCE(SUM(rp.amount_paid), 0) AS total_collected,
                        COALESCE(SUM(CASE WHEN rp.amount_expected > rp.amount_paid THEN rp.amount_expected - rp.amount_paid ELSE 0 END), 0) AS total_unpaid
                    FROM units u
                    LEFT JOIN leases l ON l.cabinet_number = u.cabinet_number AND l.is_active = 1
                    LEFT JOIN tenants t ON t.id = l.tenant_id
                    LEFT JOIN rent_payments rp ON rp.cabinet_number = u.cabinet_number
                    GROUP BY u.cabinet_number
                    ORDER BY u.floor ASC, u.cabinet_number ASC
                    """,
                    (int(year), int(year)),
                ).fetchall()
            ]

        return {
            "year": int(year),
            "monthly_rows": monthly_rows,
            "cabinet_rows": cabinet_rows,
            "totals": {
                "expected": round(total_expected, 3),
                "collected": round(total_collected, 3),
                "unpaid": round(total_unpaid, 3),
                "expenses": round(total_expenses, 3),
                "net": round(total_collected - total_expenses, 3),
            },
        }

    # ------------------------------------------------------------------
    # Documents (Coffre-fort Numérique)
    # ------------------------------------------------------------------
    def add_document(
        self,
        title: str,
        doc_type: str,
        file_path: str,
        cabinet_number: str = "",
        tenant_id: int | None = None,
    ) -> int:
        if not title.strip():
            raise ValueError("Le titre du document est obligatoire.")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO documents (cabinet_number, tenant_id, title, doc_type, file_path, uploaded_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    cabinet_number.strip(),
                    tenant_id,
                    title.strip(),
                    doc_type.strip(),
                    file_path,
                    now_str,
                ),
            )
            return int(cur.lastrowid)

    def get_documents(self, search: str = "", exact_date: str | None = None) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if exact_date:
            clauses.append("d.uploaded_at LIKE ?")
            params.append(f"{exact_date.strip()}%")
        if search.strip():
            like = f"%{escape_like(search)}%"
            clauses.append("(d.cabinet_number LIKE ? ESCAPE '\\' OR t.full_name LIKE ? ESCAPE '\\' OR d.title LIKE ? ESCAPE '\\')")
            params.extend([like, like, like])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT d.*, t.full_name AS tenant_name
                FROM documents d
                LEFT JOIN tenants t ON t.id = d.tenant_id
                {where}
                ORDER BY d.uploaded_at DESC, d.id DESC
                """,
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def get_document_by_id(self, doc_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT d.*, t.full_name AS tenant_name
                FROM documents d
                LEFT JOIN tenants t ON t.id = d.tenant_id
                WHERE d.id = ?
                """,
                (int(doc_id),),
            ).fetchone()
            return dict(row) if row else None

    def delete_document(self, doc_id: int) -> str:
        """Supprime l'entrée document et retourne le chemin relatif du fichier."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT file_path FROM documents WHERE id = ?",
                (doc_id,),
            ).fetchone()
            if not row:
                return ""
            conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
            return str(row["file_path"])
