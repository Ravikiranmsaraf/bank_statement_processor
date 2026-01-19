# logger_utils.py
import os
import hashlib
import logging
import traceback
from datetime import date

APP_NAME = "StatementProcessor"
APP_VERSION = "1.0.0"
TRIAL_DAYS = 30
APP_SECRET = "statementprocessor-v1"

def setup_logger():
    log_dir = os.path.join(
        os.getenv("LOCALAPPDATA"),
        APP_NAME,
        "logs"
    )
    os.makedirs(log_dir, exist_ok=True)

    log_file = os.path.join(log_dir, "app.log")

    logging.basicConfig(
        filename=log_file,
        filemode="w",  # overwrite every run
        level=logging.ERROR,
        format="%(asctime)s | %(levelname)s | %(message)s"
    )

    logging.error("=== APP START | version=%s ===", APP_VERSION)

def log_exception(step: str, ex: Exception):
    logging.error(
        "STEP=%s | ERROR=%s\n%s",
        step,
        repr(ex),
        traceback.format_exc()
    )
def _trial_file_path():
    return os.path.join(
        os.getenv("LOCALAPPDATA"),
        APP_NAME,
        "license",
        "trial.dat"
    )


def _hash_date(d: str) -> str:
    return hashlib.sha256(
        (d + APP_SECRET).encode("utf-8")
    ).hexdigest()


def init_or_get_trial_start():
    """
    Returns trial start date (date object)
    """
    path = _trial_file_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)

    if not os.path.exists(path):
        start = date.today().isoformat()
        h = _hash_date(start)
        with open(path, "w") as f:
            f.write(f"{start}|{h}")
        return date.fromisoformat(start)

    with open(path, "r") as f:
        content = f.read().strip()

    try:
        start_str, stored_hash = content.split("|")
        if _hash_date(start_str) != stored_hash:
            raise ValueError("Trial file tampered")
        return date.fromisoformat(start_str)
    except Exception:
        # If corrupted or tampered → permanently expired
        return date.min


def is_trial_expired():
    start = init_or_get_trial_start()
    days_used = (date.today() - start).days
    return days_used >= TRIAL_DAYS

def _license_file_path():
    return os.path.join(
        os.getenv("LOCALAPPDATA"),
        APP_NAME,
        "license",
        "license.key"
    )


def has_valid_license():
    
    path = _license_file_path()
    # print("LICENSE PATH USED:", _license_file_path())
    if not os.path.exists(path):
        return False

    try:
        data = {}
        with open(path, "r") as f:
            for line in f:
                line = line.strip()
                if not line or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip()

        expiry_str = data.get("EXPIRY")
        if not expiry_str:
            return False

        expiry_date = date.fromisoformat(expiry_str)
        return date.today() <= expiry_date

    except Exception:
        return False
    
def is_processing_allowed():
    """
    Central decision point
    """
    if not is_trial_expired():
        return True
    return has_valid_license()





