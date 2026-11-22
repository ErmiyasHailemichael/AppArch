import os

POSTGRES_DSN = os.getenv(
    "POSTGRES_DSN", "postgresql://pl_user:pl_pass@localhost:5432/premier_league"
)
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "premier_league")
