from argparse import ArgumentParser
from time import sleep
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from api.constants import OUTBOX_POLL_SECONDS
from api.outbox import KafkaPublisher, publish_pending_events


class Command(BaseCommand):
    help = "Publish pending energy.run.completed events to Kafka."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument(
            "--once", action="store_true", help="Process one batch and exit."
        )

    def handle(self, *args: str, **options: Any) -> None:
        if not settings.KAFKA_ENABLED:
            raise CommandError("Set KAFKA_ENABLED=true to publish run events.")
        publisher = KafkaPublisher()
        while True:
            failures = publish_pending_events(publisher.publish)
            if options["once"]:
                if failures:
                    raise CommandError(
                        "Delivery failed. The pending event will be retried."
                    )
                return
            sleep(OUTBOX_POLL_SECONDS)
