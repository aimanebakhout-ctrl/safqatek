"""Delete uploaded PDFs, cached answers and the database after a demo session.

Usage (server stopped): python -m scripts.purge --yes
"""
import shutil
import sys

from app import config

if __name__ == "__main__":
    if "--yes" not in sys.argv:
        sys.exit(f"Supprime tous les PDF, analyses et profils de {config.DATA_DIR}. Relancer avec --yes.")
    for folder in (config.UPLOAD_DIR, config.CACHE_DIR):
        shutil.rmtree(folder, ignore_errors=True)
    (config.DATA_DIR / "safqatek.db").unlink(missing_ok=True)
    print("Données supprimées.")
