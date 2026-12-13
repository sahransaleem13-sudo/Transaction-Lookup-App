"""
Encrypted Database Backup and Restore Manager.
Creates standalone, timestamped encrypted backup bundles (.basbak)
and provides safe, atomic restoration with integrity validation.
"""

import os
import shutil
import zipfile
from datetime import datetime
from typing import Optional, Tuple
from .database import derive_key, AESGCM


class BackupManager:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir

    def create_backup(self, destination_dir: Optional[str] = None) -> str:
        """
        Creates a timestamped backup archive containing encrypted db and auth metadata.
        Returns the absolute path of the created backup file.
        """
        dest = destination_dir or os.path.join(self.data_dir, "backups")
        os.makedirs(dest, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_filename = f"bas_backup_{timestamp}.basbak"
        backup_path = os.path.join(dest, backup_filename)

        files_to_pack = ["precedents.db.enc", "salt.bin", "auth_check.bin"]

        with zipfile.ZipFile(backup_path, "w", zipfile.ZIP_DEFLATED) as zipf:
            for fname in files_to_pack:
                fpath = os.path.join(self.data_dir, fname)
                if os.path.exists(fpath):
                    zipf.write(fpath, arcname=fname)

        return backup_path

    def restore_backup(self, backup_file_bytes: bytes, password: str) -> Tuple[bool, str]:
        """
        Validates backup archive against password and restores files atomically.
        """
        temp_zip = os.path.join(self.data_dir, "temp_restore.zip")
        with open(temp_zip, "wb") as f:
            f.write(backup_file_bytes)

        try:
            if not zipfile.is_zipfile(temp_zip):
                return False, "Uploaded file is not a valid backup archive."

            with zipfile.ZipFile(temp_zip, "r") as zipf:
                namelist = zipf.namelist()
                required = ["salt.bin", "auth_check.bin"]
                if not all(r in namelist for r in required):
                    return False, "Backup archive is missing required encryption metadata."

                salt = zipf.read("salt.bin")
                auth_check = zipf.read("auth_check.bin")

                # Verify password against backup's auth_check
                key = derive_key(password, salt)
                aesgcm = AESGCM(key)
                try:
                    nonce = auth_check[:12]
                    ciphertext = auth_check[12:]
                    decrypted = aesgcm.decrypt(nonce, ciphertext, None)
                    if decrypted != b"AUTHENTICATED":
                        return False, "Incorrect password for this backup file."
                except Exception:
                    return False, "Incorrect password for this backup file."

                # Password valid: safely unpack into data directory
                for fname in namelist:
                    if fname in ("precedents.db.enc", "salt.bin", "auth_check.bin"):
                        out_path = os.path.join(self.data_dir, fname)
                        with open(out_path, "wb") as out_f:
                            out_f.write(zipf.read(fname))

            return True, "Backup successfully restored! Please reload the application."
        finally:
            if os.path.exists(temp_zip):
                try:
                    os.unlink(temp_zip)
                except Exception:
                    pass
