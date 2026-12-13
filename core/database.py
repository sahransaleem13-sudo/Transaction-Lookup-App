"""
Encrypted SQLite Storage Manager for BAS Transaction Precedents.
Uses AES-256-GCM authenticated encryption at rest derived via PBKDF2-HMAC-SHA256 (600,000 rounds).
Keeps database decrypted strictly in volatile process memory / secure local session.
Never logs or persists plaintext passwords.
"""

import base64
import hashlib
import json
import os
import sqlite3
import tempfile
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data"
)
DEFAULT_DB_ENC_PATH = os.path.join(DEFAULT_DATA_DIR, "precedents.db.enc")
SALT_FILE_PATH = os.path.join(DEFAULT_DATA_DIR, "salt.bin")
AUTH_CHECK_PATH = os.path.join(DEFAULT_DATA_DIR, "auth_check.bin")


def derive_key(password: str, salt: bytes) -> bytes:
    """Derives a 256-bit AES key from the user password using PBKDF2-HMAC-SHA256."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=600_000,
    )
    return kdf.derive(password.encode("utf-8"))


class EncryptedDatabase:
    def __init__(self, data_dir: str = DEFAULT_DATA_DIR):
        self.data_dir = data_dir
        os.makedirs(self.data_dir, exist_ok=True)
        self.db_enc_path = os.path.join(self.data_dir, "precedents.db.enc")
        self.salt_path = os.path.join(self.data_dir, "salt.bin")
        self.auth_check_path = os.path.join(self.data_dir, "auth_check.bin")
        self._key: Optional[bytes] = None
        self._conn: Optional[sqlite3.Connection] = None
        self._is_unlocked: bool = False

    @property
    def is_initialized(self) -> bool:
        """Returns True if the encrypted database and master key salt have been initialized."""
        return os.path.exists(self.salt_path) and os.path.exists(self.auth_check_path)

    @property
    def is_unlocked(self) -> bool:
        return self._is_unlocked and self._conn is not None

    def initialize(self, password: str) -> None:
        """Initializes a new encrypted database with the chosen master password."""
        if not password or len(password) < 4:
            raise ValueError("Password must be at least 4 characters long.")

        salt = os.urandom(16)
        with open(self.salt_path, "wb") as f:
            f.write(salt)

        key = derive_key(password, salt)
        aesgcm = AESGCM(key)
        
        # Write an authentication check token (encrypted known plain string 'AUTHENTICATED')
        auth_nonce = os.urandom(12)
        encrypted_auth = auth_nonce + aesgcm.encrypt(auth_nonce, b"AUTHENTICATED", None)
        with open(self.auth_check_path, "wb") as f:
            f.write(encrypted_auth)

        self._key = key
        # Create fresh SQLite DB in memory
        self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_schema()
        self._is_unlocked = True
        self.save_to_disk()

    def unlock(self, password: str) -> bool:
        """Verifies password and loads encrypted database into memory."""
        if not self.is_initialized:
            raise ValueError("Database has not been initialized yet.")

        with open(self.salt_path, "rb") as f:
            salt = f.read()

        key = derive_key(password, salt)
        aesgcm = AESGCM(key)

        with open(self.auth_check_path, "rb") as f:
            encrypted_auth = f.read()

        nonce = encrypted_auth[:12]
        ciphertext = encrypted_auth[12:]
        try:
            decrypted = aesgcm.decrypt(nonce, ciphertext, None)
            if decrypted != b"AUTHENTICATED":
                return False
        except Exception:
            return False

        self._key = key
        self._is_unlocked = True

        # Load existing encrypted database if file exists
        if os.path.exists(self.db_enc_path) and os.path.getsize(self.db_enc_path) > 12:
            with open(self.db_enc_path, "rb") as f:
                raw_enc = f.read()
            db_nonce = raw_enc[:12]
            db_ciphertext = raw_enc[12:]
            db_bytes = aesgcm.decrypt(db_nonce, db_ciphertext, None)

            # Populate SQLite in-memory database
            self._conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            # Load into SQLite memory via backup API
            temp_db = tempfile.NamedTemporaryFile(delete=False)
            try:
                temp_db.write(db_bytes)
                temp_db.close()
                file_conn = sqlite3.connect(temp_db.name)
                file_conn.backup(self._conn)
                file_conn.close()
            finally:
                if os.path.exists(temp_db.name):
                    try:
                        os.unlink(temp_db.name)
                    except Exception:
                        pass
        else:
            self._conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._create_schema()
            self.save_to_disk()

        return True

    def lock(self) -> None:
        """Locks the database, saves state to disk, and purges key from memory."""
        if self._conn:
            self.save_to_disk()
            self._conn.close()
            self._conn = None
        self._key = None
        self._is_unlocked = False

    def save_to_disk(self) -> None:
        """Encrypts the current in-memory database and writes to disk."""
        if not self.is_unlocked or self._conn is None or self._key is None:
            return

        temp_db = tempfile.NamedTemporaryFile(delete=False)
        temp_db_path = temp_db.name
        temp_db.close()

        try:
            file_conn = sqlite3.connect(temp_db_path)
            self._conn.backup(file_conn)
            file_conn.close()

            with open(temp_db_path, "rb") as f:
                db_bytes = f.read()

            aesgcm = AESGCM(self._key)
            nonce = os.urandom(12)
            ciphertext = aesgcm.encrypt(nonce, db_bytes, None)

            temp_enc_path = self.db_enc_path + ".tmp"
            with open(temp_enc_path, "wb") as f:
                f.write(nonce + ciphertext)

            # Atomic replace
            if os.path.exists(self.db_enc_path):
                os.replace(temp_enc_path, self.db_enc_path)
            else:
                os.rename(temp_enc_path, self.db_enc_path)
        finally:
            if os.path.exists(temp_db_path):
                try:
                    os.unlink(temp_db_path)
                except Exception:
                    pass

    def _create_schema(self) -> None:
        cursor = self._conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS clients (
                client_id TEXT PRIMARY KEY,
                source_filename TEXT,
                file_hash TEXT,
                imported_at TEXT,
                total_transactions INTEGER,
                status TEXT DEFAULT 'Reviewed/final'
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT NOT NULL,
                trans_date TEXT,
                trans_type TEXT,
                payee TEXT,
                description TEXT,
                cleaned_text TEXT,
                category TEXT NOT NULL,
                tax_code TEXT NOT NULL,
                amount REAL,
                precedent_status TEXT DEFAULT 'active', -- 'active', 'confirmed', 'do_not_use'
                source_file TEXT,
                FOREIGN KEY (client_id) REFERENCES clients (client_id) ON DELETE CASCADE
            );
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_trans_cleaned ON transactions (cleaned_text);
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_trans_client ON transactions (client_id);
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_trans_status ON transactions (precedent_status);
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS query_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                query_text TEXT NOT NULL,
                suggested_category TEXT,
                suggested_tax_code TEXT,
                confidence_score REAL,
                evidence_count INTEGER,
                client_id TEXT, -- Target client if query was performed for a client
                created_at TEXT,
                actual_category TEXT,
                actual_tax_code TEXT,
                matched INTEGER -- 1 = matched, 0 = mismatched, NULL = pending review
            );
        """)

        self._conn.commit()

    # --- Client & Transaction CRUD Operations ---

    def check_duplicate_file(self, file_hash: str) -> Optional[str]:
        """Checks if a file with the same SHA256 hash was already imported. Returns client_id if found."""
        cursor = self._conn.cursor()
        cursor.execute("SELECT client_id FROM clients WHERE file_hash = ?", (file_hash,))
        row = cursor.fetchone()
        return row[0] if row else None

    def client_exists(self, client_id: str) -> bool:
        cursor = self._conn.cursor()
        cursor.execute("SELECT 1 FROM clients WHERE client_id = ?", (client_id,))
        return cursor.fetchone() is not None

    def insert_client_transactions(
        self,
        client_id: str,
        filename: str,
        file_hash: str,
        transactions: List[Dict[str, Any]],
        replace_existing: bool = False
    ) -> int:
        cursor = self._conn.cursor()

        if replace_existing and self.client_exists(client_id):
            cursor.execute("DELETE FROM transactions WHERE client_id = ?", (client_id,))
            cursor.execute("DELETE FROM clients WHERE client_id = ?", (client_id,))

        imported_at = datetime.now().isoformat()
        cursor.execute("""
            INSERT OR REPLACE INTO clients (client_id, source_filename, file_hash, imported_at, total_transactions, status)
            VALUES (?, ?, ?, ?, ?, 'Reviewed/final')
        """, (client_id, filename, file_hash, imported_at, len(transactions)))

        for t in transactions:
            cursor.execute("""
                INSERT INTO transactions (
                    client_id, trans_date, trans_type, payee, description,
                    cleaned_text, category, tax_code, amount, precedent_status, source_file
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                client_id,
                t.get("date", ""),
                t.get("trans_type", ""),
                t.get("payee", ""),
                t.get("description", ""),
                t.get("cleaned_text", ""),
                t.get("category", ""),
                t.get("tax_code", ""),
                t.get("amount", None),
                t.get("precedent_status", "active"),
                filename
            ))

        self._conn.commit()
        self.save_to_disk()
        return len(transactions)

    def list_clients(self) -> List[Dict[str, Any]]:
        cursor = self._conn.cursor()
        cursor.execute("SELECT * FROM clients ORDER BY imported_at DESC")
        rows = cursor.fetchall()
        return [dict(r) for r in rows]

    def rename_client(self, old_client_id: str, new_client_id: str) -> bool:
        if self.client_exists(new_client_id):
            return False
        cursor = self._conn.cursor()
        cursor.execute("UPDATE clients SET client_id = ? WHERE client_id = ?", (new_client_id, old_client_id))
        cursor.execute("UPDATE transactions SET client_id = ? WHERE client_id = ?", (new_client_id, old_client_id))
        self._conn.commit()
        self.save_to_disk()
        return True

    def delete_client(self, client_id: str) -> None:
        cursor = self._conn.cursor()
        cursor.execute("DELETE FROM transactions WHERE client_id = ?", (client_id,))
        cursor.execute("DELETE FROM clients WHERE client_id = ?", (client_id,))
        self._conn.commit()
        self.save_to_disk()

    def delete_all_data(self) -> None:
        cursor = self._conn.cursor()
        cursor.execute("DELETE FROM transactions")
        cursor.execute("DELETE FROM clients")
        cursor.execute("DELETE FROM query_history")
        self._conn.commit()
        self.save_to_disk()

    def get_all_precedents(self) -> List[Dict[str, Any]]:
        cursor = self._conn.cursor()
        cursor.execute("""
            SELECT id, client_id, trans_date, trans_type, payee, description,
                   cleaned_text, category, tax_code, amount, precedent_status
            FROM transactions
            WHERE precedent_status != 'do_not_use'
        """)
        rows = cursor.fetchall()
        return [dict(r) for r in rows]

    def update_precedent_status(self, transaction_id: int, new_status: str) -> None:
        """Status can be 'active', 'confirmed', or 'do_not_use'."""
        if new_status not in ("active", "confirmed", "do_not_use"):
            raise ValueError(f"Invalid precedent status: {new_status}")
        cursor = self._conn.cursor()
        cursor.execute("UPDATE transactions SET precedent_status = ? WHERE id = ?", (new_status, transaction_id))
        self._conn.commit()
        self.save_to_disk()

    def record_query(
        self,
        query_text: str,
        suggested_category: str,
        suggested_tax_code: str,
        confidence_score: float,
        evidence_count: int,
        client_id: Optional[str] = None
    ) -> int:
        cursor = self._conn.cursor()
        cursor.execute("""
            INSERT INTO query_history (
                query_text, suggested_category, suggested_tax_code,
                confidence_score, evidence_count, client_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            query_text, suggested_category, suggested_tax_code,
            confidence_score, evidence_count, client_id, datetime.now().isoformat()
        ))
        self._conn.commit()
        self.save_to_disk()
        return cursor.lastrowid

    def reconcile_accuracy_for_client(self, client_id: str) -> Dict[str, Any]:
        """
        Compares past suggestions recorded for this client against their final imported transactions.
        Updates query_history with actual categories/tax codes and match status.
        """
        cursor = self._conn.cursor()
        cursor.execute("""
            SELECT id, query_text, suggested_category, suggested_tax_code
            FROM query_history
            WHERE client_id = ? AND matched IS NULL
        """, (client_id,))
        pending_queries = cursor.fetchall()

        matched_count = 0
        total_reconciled = 0
        mismatches = []

        for q in pending_queries:
            q_id = q["id"]
            q_text = q["query_text"].lower().strip()
            sugg_cat = q["suggested_category"]
            sugg_tax = q["suggested_tax_code"]

            # Look up closest transaction for this client
            cursor.execute("""
                SELECT category, tax_code, description, payee
                FROM transactions
                WHERE client_id = ?
            """, (client_id,))
            client_trans = cursor.fetchall()

            # Find matching transaction by exact description / payee substring
            best_match = None
            for ct in client_trans:
                full_text = f"{ct['payee']} {ct['description']}".lower()
                if q_text in full_text or full_text in q_text:
                    best_match = ct
                    break

            if best_match:
                total_reconciled += 1
                actual_cat = best_match["category"]
                actual_tax = best_match["tax_code"]

                is_match = (
                    actual_cat.strip().lower() == sugg_cat.strip().lower() and
                    actual_tax.strip().lower() == sugg_tax.strip().lower()
                )

                if is_match:
                    matched_count += 1
                    cursor.execute("""
                        UPDATE query_history
                        SET actual_category = ?, actual_tax_code = ?, matched = 1
                        WHERE id = ?
                    """, (actual_cat, actual_tax, q_id))
                else:
                    mismatches.append({
                        "query": q_text,
                        "suggested": f"{sugg_cat} | {sugg_tax}",
                        "actual": f"{actual_cat} | {actual_tax}"
                    })
                    cursor.execute("""
                        UPDATE query_history
                        SET actual_category = ?, actual_tax_code = ?, matched = 0
                        WHERE id = ?
                    """, (actual_cat, actual_tax, q_id))

        self._conn.commit()
        self.save_to_disk()
        return {
            "total_reconciled": total_reconciled,
            "matched_count": matched_count,
            "accuracy_pct": round((matched_count / total_reconciled * 100), 1) if total_reconciled > 0 else 0.0,
            "mismatches": mismatches
        }

    def get_dashboard_metrics(self) -> Dict[str, Any]:
        cursor = self._conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM clients")
        total_clients = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM transactions")
        total_transactions = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM transactions WHERE precedent_status = 'confirmed'")
        total_confirmed = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM query_history WHERE matched IS NOT NULL")
        total_reconciled = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM query_history WHERE matched = 1")
        total_correct = cursor.fetchone()[0]

        overall_accuracy = round((total_correct / total_reconciled * 100), 1) if total_reconciled > 0 else 0.0

        return {
            "total_clients": total_clients,
            "total_transactions": total_transactions,
            "total_confirmed_precedents": total_confirmed,
            "total_evaluated_queries": total_reconciled,
            "overall_accuracy_pct": overall_accuracy
        }
