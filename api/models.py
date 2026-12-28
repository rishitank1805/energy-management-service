import uuid

from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


def nonnegative_float_field(minimum: float = 0) -> models.FloatField:
    return models.FloatField(validators=[MinValueValidator(minimum)])


class Demand(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    site = models.UUIDField()
    timestamp = models.DateTimeField()
    load_kw = nonnegative_float_field()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["site", "timestamp"], name="unique_record")
        ]


class Run(models.Model):
    site = models.UUIDField(db_index=True)
    created = models.DateTimeField(auto_now_add=True)
    result = models.JSONField()


class RunCompletedEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.OneToOneField(Run, on_delete=models.PROTECT)
    payload = models.JSONField()
    available_at = models.DateTimeField(default=timezone.now)
    published_at = models.DateTimeField(null=True)
    attempts = models.PositiveIntegerField(default=0)

    class Meta:
        indexes = (models.Index(fields=["published_at", "available_at"]),)
