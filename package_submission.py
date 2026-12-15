"""
Submission Packager
Creates the official, reproducible submission .zip file for the CSZ Hackathon.
"""

import hashlib
import os
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.config import config  # noqa: E402

APP_ID = config.APP_IDENTIFIER
OUTPUT_ZIP = PROJECT_ROOT / f"{APP_ID}.zip"

EXCLUDE_DIRS = {
    ".git",
    ".pytest_cache",
    "__pycache__",
    ".idea",
    ".vscode",
    ".venv",
    "venv",
    "data",
    "node_modules",
    ".oxlint",
    ".gradle",
    "build",
    "strix_runs",
}

EXCLUDE_EXTENSIONS = {
    ".pyc",
    ".pyo",
    ".db",
    ".db-shm",
    ".db-wal",
    ".sqlite",
    ".sqlite3",
    ".zip",
    ".iml",
}

EXCLUDE_FILES = {
    ".env",
    ".env.local",
    ".env.production",
    ".local_api_key",
    ".local_secret",
    ".local_storage_key",
    "IMPLEMENTATION_AUDIT.md",
    OUTPUT_ZIP.name,
}


def create_submission_zip():
    print("=" * 65)
    print(" PACKAGING CSZ HACKATHON SUBMISSION ZIP")
    print(f" App Identifier: {APP_ID}")
    print(f" Target File:    {OUTPUT_ZIP.name}")
    print("=" * 65)

    with zipfile.ZipFile(OUTPUT_ZIP, "w", zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(PROJECT_ROOT):
            # Prune excluded directories
            dirs[:] = sorted(d for d in dirs if d not in EXCLUDE_DIRS)

            for file in sorted(files):
                file_path = Path(root) / file
                if file_path.suffix.lower() in EXCLUDE_EXTENSIONS or file in EXCLUDE_FILES:
                    continue
                if file.startswith(".env.") and file != ".env.example":
                    continue

                rel_path = file_path.relative_to(PROJECT_ROOT)
                zipf.write(file_path, arcname=str(rel_path))
                print(f"  + Added: {rel_path}")

    # Calculate SHA256 Checksum
    hasher = hashlib.sha256()
    with open(OUTPUT_ZIP, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    sha256_hash = hasher.hexdigest()

    file_size_kb = OUTPUT_ZIP.stat().st_size / 1024

    print("\n" + "=" * 65)
    print(" SUBMISSION ZIP CREATED SUCCESSFULLY!")
    print(f" Location: {OUTPUT_ZIP}")
    print(f" Size:     {file_size_kb:.2f} KB")
    print(f" SHA256:   {sha256_hash}")
    print("=" * 65)
    return OUTPUT_ZIP, sha256_hash


if __name__ == "__main__":
    create_submission_zip()
