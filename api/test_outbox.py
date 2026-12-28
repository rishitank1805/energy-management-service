import json
from unittest.mock import Mock, patch
from uuid import uuid4

from confluent_kafka import KafkaError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.utils import timezone

from .constants import RUN_COMPLETED_TOPIC
from .models import Run, RunCompletedEvent
from .outbox import KafkaPublisher, publish_pending_events
from .services import save_completed_run


@override_settings(KAFKA_ENABLED=True)
class RunOutboxTests(TestCase):
    def setUp(self) -> None:
        self.site = uuid4()
        self.result = {
            "baseline": {"cost_eur": 1.15},
            "optimized": {"cost_eur": 0.55},
            "savings_eur": 0.60,
            "scenario": {"rows": []},
        }

    @override_settings(KAFKA_ENABLED=False)
    def test_disabled_keeps_run_without_creating_event(self) -> None:
        run = save_completed_run(self.site, self.result)
        self.assertEqual(run.result, self.result)
        self.assertFalse(RunCompletedEvent.objects.exists())
        with self.assertRaises(CommandError):
            call_command("publish_run_events", once=True)

    def test_event_write_failure_rolls_back_run(self) -> None:
        with (
            patch.object(RunCompletedEvent, "save", side_effect=IntegrityError),
            self.assertRaises(IntegrityError),
        ):
            save_completed_run(self.site, self.result)
        self.assertFalse(Run.objects.exists())

    def test_publish_once_with_site_key_and_stable_payload(self) -> None:
        run = save_completed_run(self.site, self.result)
        event = RunCompletedEvent.objects.get(run=run)
        with patch("api.outbox.Producer") as factory:
            producer = factory.return_value
            producer.flush.return_value = 0
            call_command("publish_run_events", once=True)
            call_command("publish_run_events", once=True)
            producer.produce.assert_called_once()
            args, kwargs = producer.produce.call_args
            self.assertEqual(args, (RUN_COMPLETED_TOPIC,))
            self.assertEqual(kwargs["key"], str(self.site))
            self.assertEqual(
                json.loads(kwargs["value"]),
                {
                    "event_id": str(event.id),
                    "event_type": "energy.run.completed",
                    "schema_version": 1,
                    "occurred_at": run.created.isoformat(),
                    "site_id": str(self.site),
                    "run_id": run.pk,
                    "baseline_cost_eur": 1.15,
                    "optimized_cost_eur": 0.55,
                    "savings_eur": 0.60,
                },
            )
        event.refresh_from_db()
        self.assertIsNotNone(event.published_at)

    def test_delivery_error_retries_same_event_after_delay(self) -> None:
        save_completed_run(self.site, self.result)
        event = RunCompletedEvent.objects.get()
        with patch("api.outbox.Producer"):
            publisher = KafkaPublisher()
            publisher.producer.flush.return_value = 0
            publisher.producer.produce.side_effect = lambda *args, **kwargs: kwargs[
                "on_delivery"
            ](KafkaError(KafkaError.REQUEST_TIMED_OUT), None)
            with self.assertLogs("api.outbox", level="WARNING"):
                self.assertEqual(publish_pending_events(publisher.publish), 1)
        event.refresh_from_db()
        self.assertIsNone(event.published_at)
        self.assertGreater(event.available_at, timezone.now())
        send = Mock()
        publish_pending_events(send)
        send.assert_not_called()
        RunCompletedEvent.objects.update(available_at=timezone.now())
        publish_pending_events(send)
        send.assert_called_once_with(event)
        event.refresh_from_db()
        self.assertEqual(event.attempts, 2)
        self.assertIsNotNone(event.published_at)

    def test_lease_prevents_concurrent_send_and_expires_after_crash(self) -> None:
        save_completed_run(self.site, self.result)
        competing_send = Mock()

        def crash(event: RunCompletedEvent) -> None:
            publish_pending_events(competing_send)
            raise SystemExit

        with self.assertRaises(SystemExit):
            publish_pending_events(crash)
        competing_send.assert_not_called()
        RunCompletedEvent.objects.update(available_at=timezone.now())
        publish_pending_events(competing_send)
        competing_send.assert_called_once()

    def test_unacknowledged_delivery_keeps_event_pending(self) -> None:
        save_completed_run(self.site, self.result)
        with (
            patch("api.outbox.Producer") as factory,
            self.assertLogs("api.outbox", level="WARNING"),
            self.assertRaises(CommandError),
        ):
            factory.return_value.flush.return_value = 1
            call_command("publish_run_events", once=True)
        event = RunCompletedEvent.objects.get()
        self.assertIsNone(event.published_at)
        self.assertEqual(event.attempts, 1)
