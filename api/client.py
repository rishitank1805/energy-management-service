import json
import os
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID

from rest_framework import status
from rest_framework.exceptions import (
    APIException,
    NotAuthenticated,
    PermissionDenied,
    ValidationError,
)
from rest_framework.request import Request as ApiRequest

from .constants import REQUEST_TIMEOUT_SECONDS, SERVICE_URLS, WRITE_ROLES


class ServiceUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE


def service_url(service: str) -> str:
    variable = service.upper().replace("-", "_") + "_URL"
    return os.getenv(variable, SERVICE_URLS[service]).rstrip("/")


def request_service(
    request: ApiRequest, service: str, path: str, body: dict[str, Any] | None = None
) -> dict[str, Any] | list[dict[str, Any]]:
    token = request.headers.get("Authorization", "")
    if not token.startswith("Bearer "):
        raise NotAuthenticated()
    req = Request(
        service_url(service) + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": token, "Content-Type": "application/json"},
    )
    try:
        with urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return json.load(response)
    except HTTPError as exc:
        if exc.code in (401, 403, 404):
            raise PermissionDenied("Check token and site membership.") from exc
        if exc.code == 400:
            raise ValidationError(json.load(exc)) from exc
        raise ServiceUnavailable(service + " failed") from exc
    except (OSError, ValueError) as exc:
        raise ServiceUnavailable(service + " unavailable") from exc


def authorize_site_access(request: ApiRequest, site: UUID, write: bool = False) -> None:
    access = request_service(request, "fleet", f"/sites/{site}/")
    if not isinstance(access, dict) or "role" not in access:
        raise ServiceUnavailable("Invalid fleet response")
    if write and access["role"] not in WRITE_ROLES:
        raise PermissionDenied()
