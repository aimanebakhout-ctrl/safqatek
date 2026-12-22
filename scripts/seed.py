"""Usage: python -m scripts.seed"""
from app.db import SessionLocal, init_db
from app.profiles import seed

if __name__ == "__main__":
    init_db()
    with SessionLocal() as db:
        seed(db)
    print("Test profiles ready.")
