from uuid import UUID

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from .client import authorize_site_access
from .constants import RECENT_RUN_LIMIT
from .models import Demand, Run
from .serializers import DemandSerializer, EnergyRunRequestSerializer
from .services import execute_energy_run


@api_view(["GET", "POST"])
@permission_classes([])
def list_or_create_demand_records(request: Request, site: UUID) -> Response:
    authorize_site_access(request, site, write=request.method == "POST")
    if request.method == "GET":
        records = Demand.objects.filter(site=site).order_by("timestamp", "id")
        return Response(DemandSerializer(records, many=True).data)
    if not isinstance(request.data, dict):
        raise ValidationError("Object required")
    serializer = DemandSerializer(data={**request.data, "site": str(site)})
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(serializer.data, status=status.HTTP_201_CREATED)


@api_view(["GET", "POST"])
@permission_classes([])
def list_or_create_energy_runs(request: Request, site: UUID) -> Response:
    authorize_site_access(request, site, write=request.method == "POST")
    if request.method == "GET":
        runs = (
            Run.objects.filter(site=site)
            .order_by("-created")
            .values()[:RECENT_RUN_LIMIT]
        )
        return Response(list(runs))
    serializer = EnergyRunRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    run = execute_energy_run(request, site, **serializer.validated_data)
    return Response({**run.result, "id": run.pk}, status=status.HTTP_201_CREATED)
