import uuid

from django.core.validators import MinValueValidator
from django.db import models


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
