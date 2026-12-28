import math
from typing import Any

from rest_framework import serializers

from .constants import MAX_SLOTS, SLOT_MINUTES
from .models import Demand


class DemandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Demand
        fields = "__all__"

    def validate(self, data: dict[str, Any]) -> dict[str, Any]:
        if any(isinstance(x, float) and not math.isfinite(x) for x in data.values()):
            raise serializers.ValidationError("Finite values required")
        timestamp = data["timestamp"]
        if timestamp.minute % SLOT_MINUTES or timestamp.second or timestamp.microsecond:
            raise serializers.ValidationError("Use quarter-hour intervals")

        return data


class EnergyRunRequestSerializer(serializers.Serializer):
    start = serializers.DateTimeField()
    slots = serializers.IntegerField(min_value=1, max_value=MAX_SLOTS)
