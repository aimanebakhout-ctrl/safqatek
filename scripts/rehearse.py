"""Run the whole demo flow several times on a throwaway database.

Usage: python -m scripts.rehearse tender.pdf [runs]
"""
import os
import sys
import tempfile
import time

if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    real_data = os.getenv("DATA_DIR", "data")
    os.environ["DATA_DIR"] = tempfile.mkdtemp()
    os.environ.pop("DATABASE_URL", None)

    from fastapi.testclient import TestClient

    from app import config
    from app.main import app

    config.CACHE_DIR = config.Path(real_data) / "cache"  # reuse answers already paid for
    with open(sys.argv[1], "rb") as handle:
        pdf = handle.read()
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    with TestClient(app) as client:
        for run in range(1, runs + 1):
            started = time.perf_counter()
            tid = client.post("/tenders", files={"file": ("ao.pdf", pdf)}).json()["tender_id"]
            status = client.get(f"/tenders/{tid}/status").json()
            if status["status"] != "termine":
                sys.exit(f"Essai {run} : {status['error']}")
            for url in ("matrix?profile_id=1", "gaps?profile_id=1",
                        "export?profile_id=1", "export?profile_id=1&format=docx"):
                client.get(f"/tenders/{tid}/{url}").raise_for_status()
            print(f"Essai {run}/{runs} réussi en {time.perf_counter() - started:.1f} s")
