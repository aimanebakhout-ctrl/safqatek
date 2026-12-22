"""Settings read from environment variables (see .env.example)."""
import os
from pathlib import Path


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


ROOT = Path(__file__).resolve().parent.parent
_load_dotenv(ROOT / ".env")


def _resolve_data_dir() -> Path:
    """Writable data directory.

    On read-only deployment filesystems (e.g. Vercel's /var/task) the project
    data dir cannot be created, so fall back to /tmp which is writable at
    runtime. An explicit DATA_DIR environment variable is always respected.
    """
    requested = Path(os.getenv("DATA_DIR", ROOT / "data"))
    try:
        requested.mkdir(parents=True, exist_ok=True)
        marker = requested / ".safqatek_write_test"
        marker.touch()
        marker.unlink()
    except OSError:
        requested = Path("/tmp") / "safqatek-data"
        requested.mkdir(parents=True, exist_ok=True)
    return requested


DATA_DIR = _resolve_data_dir()
UPLOAD_DIR = DATA_DIR / "uploads"
CACHE_DIR = DATA_DIR / "cache"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
CACHE_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'safqatek.db'}")

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "demo")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")
LLM_VISION = os.getenv("LLM_VISION", "false").lower() == "true"

# Per-window cache of LLM answers: saves cost and replays a demo if the API is down.
LLM_CACHE = os.getenv("LLM_CACHE", "true").lower() == "true"
CACHE_DIR = DATA_DIR / "cache"

OCR_LANGS = os.getenv("OCR_LANGS", "fra+ara")
WINDOW_SIZE = int(os.getenv("WINDOW_SIZE", "5"))
CONFIDENCE_MIN = float(os.getenv("CONFIDENCE_MIN", "0.6"))
FUZZY_MIN = float(os.getenv("FUZZY_MIN", "85"))
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "25"))
CLASS_ORDER = [c.strip().upper() for c in os.getenv("CLASS_ORDER", "5,4,3,2,1,S").split(",")]

# Estimated days needed to obtain a missing document (rule R1). Assumptions to calibrate.
DAYS_TO_OBTAIN = {
    "attestation_fiscale": 5,
    "attestation_cnss": 5,
    "registre_commerce": 2,
    "caution_provisoire": 7,
    "qualification": 60,
    "reference": 15,
}
DEFAULT_DAYS_TO_OBTAIN = 7
