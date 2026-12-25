"""Run the complete demo flow 10 times over real HTTP against the Docker CMD.

Usage: python -m scripts.rehearse_http [runs] [port]
Checks the seeded demo AND a real upload (cached LLM answers) from PDF to exports.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

import httpx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 10
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8765
EXTERNAL = os.getenv("REHEARSE_URL", "").rstrip("/")
BASE = EXTERNAL or f"http://127.0.0.1:{PORT}"

proc = None
if not EXTERNAL:
    env = os.environ.copy()
    env["DATA_DIR"] = os.getenv("REHEARSE_DATA") or tempfile.mkdtemp(prefix="safqatek_rehearse_")
    os.makedirs(env["DATA_DIR"], exist_ok=True)
    env["ALLOWED_HOSTS"] = "127.0.0.1,localhost"
    if env.get("LLM_API_KEY") and env.get("LLM_MODEL"):
        env["LLM_PROVIDER"] = "openai"
        env["LLM_CACHE"] = "true"
    else:
        env["LLM_PROVIDER"] = "demo"

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
results = []
try:
    with httpx.Client(base_url=BASE, timeout=120) as client:
        for _ in range(60):
            try:
                if client.get("/").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.5)
        else:
            sys.exit("Le serveur ne démarre pas.")

        pdf = open(os.path.join(ROOT, "samples", "cps_demo_fictif.pdf"), "rb").read()
        for run in range(1, RUNS + 1):
            start = time.perf_counter()
            for url in (
                "/", "/ui/tenders/1",
                "/tenders/1/status", "/tenders/1/requirements",
                "/tenders/1/matrix?profile_id=1", "/tenders/1/gaps?profile_id=1",
                "/tenders/1/export?profile_id=1", "/tenders/1/page/2",
            ):
                r = client.get(url)
                r.raise_for_status()
            docx = client.get("/tenders/1/export?profile_id=1&format=docx")
            docx.raise_for_status()
            assert docx.content[:2] == b"PK", "DOCX invalide"
            assert client.get("/tenders/1/export?profile_id=1").content[:4] == b"%PDF", "PDF invalide"

            up = client.post("/tenders", files={"file": ("cps_demo_fictif.pdf", pdf, "application/pdf")})
            up.raise_for_status()
            tid = up.json()["tender_id"]
            status = None
            for _ in range(180):
                status = client.get(f"/tenders/{tid}/status").json()
                if status["status"] in ("termine", "erreur"):
                    break
                time.sleep(0.5)
            assert status["status"] == "termine", f"Essai {run}: {status}"
            for url in (
                f"/ui/tenders/{tid}", f"/tenders/{tid}/matrix?profile_id=1",
                f"/tenders/{tid}/gaps?profile_id=1", f"/tenders/{tid}/export?profile_id=1",
                f"/tenders/{tid}/export?profile_id=1&format=docx",
            ):
                client.get(url).raise_for_status()
            client.post(f"/tenders/{tid}/outline?profile_id=1").raise_for_status()
            elapsed = round(time.perf_counter() - start, 2)
            results.append({"essai": run, "duree_s": elapsed, "mode": status["mode"]})
            print(f"Essai {run}/{RUNS} OK en {elapsed} s (mode={status['mode']})", flush=True)
finally:
    if proc is not None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()

report = {"reussis": len(results), "total": RUNS,
          "duree_totale_s": round(sum(r["duree_s"] for r in results), 2),
          "essais": results}
print(json.dumps({k: v for k, v in report.items() if k != "essais"}, ensure_ascii=False))
sys.exit(0 if report["reussis"] == RUNS else 1)
