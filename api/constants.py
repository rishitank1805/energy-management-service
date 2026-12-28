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

RUN_COMPLETED_TOPIC = "energy.run.completed"
RUN_EVENT_VERSION = 1
DEFAULT_KAFKA_BROKERS = "127.0.0.1:9092"
DELIVERY_TIMEOUT_SECONDS = 10
OUTBOX_LEASE_SECONDS = 30
OUTBOX_POLL_SECONDS = 2
OUTBOX_RETRY_SECONDS = 15
OUTBOX_BATCH_SIZE = 50
