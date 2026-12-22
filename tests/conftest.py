import os
import tempfile

# Tests never touch real data and never call a real LLM.
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["LLM_PROVIDER"] = "demo"
os.environ.pop("DATABASE_URL", None)
