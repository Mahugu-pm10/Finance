import os

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class Config:
    SECRET_KEY = os.environ.get("KIASI_SECRET_KEY", "dev-secret-key-change-me-kiasi")
    DATABASE_PATH = os.environ.get("KIASI_DATABASE", os.path.join(BASE_DIR, "instance", "kiasi.sqlite3"))
    SEED_DEMO_DATA = os.environ.get("KIASI_SEED_DEMO", "1") != "0"
    CURRENCY_SYMBOL = "KSh"
