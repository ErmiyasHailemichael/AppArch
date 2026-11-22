import logging
from contextlib import contextmanager

from fastapi import HTTPException
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, PyMongoError, WriteError

from .config import MONGO_DB, MONGO_URI

log = logging.getLogger(__name__)

# tz_aware=True so datetimes come back as UTC-aware values.
client = MongoClient(MONGO_URI, tz_aware=True, serverSelectionTimeoutMS=3000)
matches = client[MONGO_DB]["matches"]


@contextmanager
def handle_mongo_errors():
    """Translate driver errors into clean HTTP errors."""
    try:
        yield
    except WriteError:
        # Rejected by the collection's $jsonSchema validator.
        raise HTTPException(status_code=400, detail="Document rejected by database validation")
    except ConnectionFailure:
        log.exception("MongoDB unavailable")
        raise HTTPException(status_code=503, detail="Database unavailable")
    except PyMongoError:
        log.exception("MongoDB error")
        raise HTTPException(status_code=500, detail="Database error")
