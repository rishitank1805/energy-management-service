from datetime import timedelta

SERVICE_NAME = "energy-management"
DEFAULT_PORT = 8005
SERVICE_URLS = {
    "fleet": "http://127.0.0.1:8000",
    "pv": "http://127.0.0.1:8001",
    "battery": "http://127.0.0.1:8002",
    "smart-charging": "http://127.0.0.1:8003",
    "energy-market": "http://127.0.0.1:8004",
    "optimization": "http://127.0.0.1:8006",
    "simulation": "http://127.0.0.1:8007",
}
REQUEST_TIMEOUT_SECONDS = 12
WRITE_ROLES = ("admin", "operator")
SLOT_MINUTES = 15
MAX_SLOTS = 192
RECENT_RUN_LIMIT = 20

SLOT_DURATION = timedelta(minutes=SLOT_MINUTES)
