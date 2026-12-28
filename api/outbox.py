import json
import logging
from collections.abc import Callable
from datetime import timedelta

from confluent_kafka import KafkaError, KafkaException, Message, Producer
from django.conf import settings
from django.utils import timezone

from .constants import (
    DELIVERY_TIMEOUT_SECONDS,
    OUTBOX_BATCH_SIZE,
    OUTBOX_LEASE_SECONDS,
    OUTBOX_RETRY_SECONDS,
    RUN_COMPLETED_TOPIC,
)
from .models import RunCompletedEvent

logger = logging.getLogger(__name__)


class KafkaPublisher:
    def __init__(self) -> None:
        self.producer = Producer(
            {
                "bootstrap.servers": settings.KAFKA_BOOTSTRAP_SERVERS,
                "enable.idempotence": True,
                "acks": "all",
                "message.timeout.ms": DELIVERY_TIMEOUT_SECONDS * 1000,
            }
        )

    def publish(self, event: RunCompletedEvent) -> None:
        errors: list[KafkaError] = []

        def on_delivery(error: KafkaError | None, message: Message) -> None:
            if error is not None:
                errors.append(error)

        self.producer.produce(
            RUN_COMPLETED_TOPIC,
            key=event.payload["site_id"],
            value=json.dumps(event.payload, allow_nan=False).encode(),
            on_delivery=on_delivery,
        )
        if self.producer.flush(DELIVERY_TIMEOUT_SECONDS + 1):
            raise TimeoutError("Kafka delivery acknowledgement timed out")
        if errors:
            raise KafkaException(errors[0])


def publish_pending_events(publish: Callable[[RunCompletedEvent], None]) -> int:
    """Publish one batch and return the number of failed deliveries."""
    pending = RunCompletedEvent.objects.filter(published_at__isnull=True)
    batch = pending.filter(available_at__lte=timezone.now()).order_by(
        "available_at", "id"
    )[:OUTBOX_BATCH_SIZE]
    failures = 0
    for event in batch:
        # Claim just before sending. A crashed worker's lease expires automatically.
        now = timezone.now()
        claimed = pending.filter(
            pk=event.pk, attempts=event.attempts, available_at__lte=now
        ).update(
            attempts=event.attempts + 1,
            available_at=now + timedelta(seconds=OUTBOX_LEASE_SECONDS),
        )
        if not claimed:
            continue
        # A stale worker cannot overwrite a newer attempt after its lease expires.
        owned = pending.filter(pk=event.pk, attempts=event.attempts + 1)
        try:
            publish(event)
        except (KafkaException, BufferError, TimeoutError, ValueError) as error:
            failures += 1
            logger.warning("Event %s will be retried: %s", event.pk, error)
            owned.update(
                available_at=timezone.now() + timedelta(seconds=OUTBOX_RETRY_SECONDS)
            )
            break
        else:
            owned.update(published_at=timezone.now())
    return failures
