from collections import defaultdict
from datetime import datetime
from typing import Any
from uuid import UUID

from rest_framework.exceptions import ValidationError
from rest_framework.request import Request

from .client import ServiceUnavailable, request_service
from .constants import SLOT_DURATION
from .models import Demand, Run

Record = dict[str, Any]


def fetch_site_records(request: Request, site: UUID, service: str) -> list[Record]:
    records = request_service(request, service, f"/sites/{site}/records/")
    if not isinstance(records, list):
        raise ServiceUnavailable(f"Invalid {service} records")
    return records


def build_interval_rows(
    site: UUID,
    start: datetime,
    slots: int,
    tariffs: list[Record],
    generation: list[Record],
) -> list[Record]:
    demand = dict(
        Demand.objects.filter(
            site=site, timestamp__gte=start, timestamp__lt=start + slots * SLOT_DURATION
        ).values_list("timestamp", "load_kw")
    )
    prices = {datetime.fromisoformat(record["timestamp"]): record for record in tariffs}
    solar: dict[datetime, float] = defaultdict(float)
    for record in generation:
        solar[datetime.fromisoformat(record["timestamp"])] += record["generation_kw"]
    rows = []
    for index in range(slots):
        timestamp = start + SLOT_DURATION * index
        if timestamp not in demand or timestamp not in solar or timestamp not in prices:
            raise ValidationError(f"Missing demand, PV or tariff at {timestamp}")
        tariff = prices[timestamp]
        rows.append(
            dict(
                timestamp=timestamp.isoformat(),
                load_kw=demand[timestamp],
                pv_kw=solar[timestamp],
                import_eur_kwh=tariff["import_eur_kwh"],
                export_eur_kwh=tariff["export_eur_kwh"],
            )
        )
    return rows


def initial_battery_snapshot(records: list[Record], start: datetime) -> Record:
    for record in records:
        if datetime.fromisoformat(record["timestamp"]) == start:
            return record
    raise ValidationError("Provide an initial battery snapshot")


def build_charging_jobs(
    sessions: list[Record], start: datetime, finish: datetime
) -> list[Record]:
    jobs = []
    for session in sessions:
        arrival = datetime.fromisoformat(session["timestamp"])
        departure = datetime.fromisoformat(session["departure"])
        if arrival >= finish or departure <= start:
            continue
        if arrival < start or departure > finish:
            raise ValidationError("Include complete charging sessions")
        jobs.append(
            dict(
                session,
                start=(arrival - start) // SLOT_DURATION,
                end=(departure - start) // SLOT_DURATION,
            )
        )
    return jobs


def evaluate_scenario(
    request: Request, site: UUID, service: str, scenario: Record
) -> Record:
    result = request_service(request, service, f"/sites/{site}/evaluate/", scenario)
    if not isinstance(result, dict):
        raise ServiceUnavailable(f"Invalid {service} result")
    return result


def execute_energy_run(
    request: Request, site: UUID, start: datetime, slots: int
) -> Run:
    rows = build_interval_rows(
        site,
        start,
        slots,
        fetch_site_records(request, site, "energy-market"),
        fetch_site_records(request, site, "pv"),
    )
    battery = initial_battery_snapshot(
        fetch_site_records(request, site, "battery"), start
    )
    jobs = build_charging_jobs(
        fetch_site_records(request, site, "smart-charging"),
        start,
        start + slots * SLOT_DURATION,
    )
    scenario: Record = dict(rows=rows, battery=battery, jobs=jobs)
    scenario["plan"] = evaluate_scenario(request, site, "optimization", scenario)
    result = evaluate_scenario(request, site, "simulation", scenario)
    return Run.objects.create(site=site, result={**result, "scenario": scenario})
