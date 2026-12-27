import re
from datetime import datetime, timezone
from ipaddress import ip_address
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.router import require_admin, require_csrf
from app.database import get_db
from app.device_secrets import DeviceSecretError, decrypt_community, encrypt_community
from app.drivers.apc import is_apc_enterprise
from app.drivers.snmp import SnmpConnectionError, identify_device
from app.models import DeviceAuditEvent, ManagedDevice, User

router = APIRouter(prefix="/api/devices", tags=["devices"])


def _validate_host(value: str) -> str:
    value = value.strip()
    if not value or len(value) > 253:
        raise ValueError("Host must be an IP address or hostname")
    try:
        return str(ip_address(value))
    except ValueError:
        pass
    labels = value.split(".")
    if ":" in value or any(
        re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label) is None
        for label in labels
    ):
        raise ValueError("Host must be an IP address or hostname")
    return value.lower()


class DeviceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=128)
    host: str = Field(min_length=1, max_length=253)
    port: int = Field(default=161, ge=1, le=65535)
    kind: Literal["ups", "pdu"]
    model: str | None = Field(default=None, max_length=128)
    snmp_version: Literal["v1", "v2c"]
    community: str = Field(min_length=1, max_length=255)

    @field_validator("name", "model")
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Value cannot be empty")
        return value

    @field_validator("host")
    @classmethod
    def validate_host(cls, value: str) -> str:
        return _validate_host(value)


class DeviceUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=128)
    host: str | None = Field(default=None, min_length=1, max_length=253)
    port: int | None = Field(default=None, ge=1, le=65535)
    kind: Literal["ups", "pdu"] | None = None
    model: str | None = Field(default=None, max_length=128)
    snmp_version: Literal["v1", "v2c"] | None = None
    community: str | None = Field(default=None, min_length=1, max_length=255)

    @field_validator("name", "model")
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Value cannot be empty")
        return value

    @field_validator("host")
    @classmethod
    def validate_host(cls, value: str | None) -> str | None:
        return _validate_host(value) if value is not None else None


class OutputLineResponse(BaseModel):
    index: int
    voltage_v: float | None
    current_a: float | None
    power_w: float | None
    load_percent: float | None


class MeasurementsResponse(BaseModel):
    agent_uptime_ticks: int | None
    battery_status: int | None
    battery_minutes: int | None
    battery_charge_percent: int | None
    battery_voltage_v: float | None
    battery_current_a: float | None
    output_source: int | None
    output_lines: list[OutputLineResponse]
    output_truncated: bool
    warnings: list[str]


class DeviceResponse(BaseModel):
    id: int
    name: str
    host: str
    port: int
    kind: str
    model: str | None
    snmp_version: str
    credential_configured: bool
    connection_status: str
    last_test_at: datetime | None
    sys_description: str | None
    sys_object_id: str | None
    apc_enterprise: bool
    polling_enabled: bool
    poll_interval_seconds: int
    last_check_source: str | None
    measurements_enabled: bool
    measurements_at: datetime | None
    measurements_status: str | None
    measurements: MeasurementsResponse | None


class DiscoveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hosts: list[str] = Field(min_length=1, max_length=16)
    port: int = Field(default=161, ge=1, le=65535)
    snmp_version: Literal["v1", "v2c"]
    community: str = Field(min_length=1, max_length=255)
    confirmed: Literal[True]

    @field_validator("hosts")
    @classmethod
    def validate_hosts(cls, values: list[str]) -> list[str]:
        hosts = [_validate_host(value) for value in values]
        if len(set(hosts)) != len(hosts):
            raise ValueError("Duplicate hosts are not allowed")
        return hosts


class DiscoveryResult(BaseModel):
    host: str
    success: bool
    message: str
    sys_description: str | None = None
    sys_object_id: str | None = None
    apc_enterprise: bool = False


class PollingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool
    interval_seconds: int = Field(default=60, ge=30, le=3600)
    confirmed: Literal[True]
    measurements_enabled: bool | None = None

    @model_validator(mode="after")
    def validate_measurements(self):
        if self.measurements_enabled and not self.enabled:
            raise ValueError("Measurements require identity polling")
        return self


class ConnectionTestRequest(BaseModel):
    confirmed: Literal[True]


class ConnectionTestResponse(BaseModel):
    success: bool
    message: str
    sys_description: str | None = None
    sys_object_id: str | None = None
    tested_at: datetime


class DeviceAuditResponse(BaseModel):
    id: int
    device_name: str
    actor_name: str
    action: str
    outcome: str
    details: str
    created_at: datetime


def _record_event(
    db: Session,
    device: ManagedDevice,
    actor: User,
    action: str,
    outcome: str,
    details: str,
) -> None:
    db.add(
        DeviceAuditEvent(
            device_id=device.id,
            device_name=device.name,
            actor_id=actor.id,
            actor_name=actor.username,
            action=action,
            outcome=outcome,
            details=details,
        )
    )


def _response(device: ManagedDevice) -> DeviceResponse:
    return DeviceResponse(
        id=device.id,
        name=device.name,
        host=device.host,
        port=device.port,
        kind=device.kind,
        model=device.model,
        snmp_version=device.snmp_version,
        credential_configured=bool(device.community_encrypted),
        connection_status=device.connection_status,
        last_test_at=device.last_test_at,
        sys_description=device.sys_description,
        sys_object_id=device.sys_object_id,
        apc_enterprise=is_apc_enterprise(device.sys_object_id),
        polling_enabled=device.polling_enabled,
        poll_interval_seconds=device.poll_interval_seconds,
        last_check_source=device.last_check_source,
        measurements_enabled=device.measurements_enabled,
        measurements_at=device.measurements_at,
        measurements_status=device.measurements_status,
        measurements=MeasurementsResponse.model_validate(device.measurements) if device.measurements is not None else None,
    )


@router.post("/discover", response_model=list[DiscoveryResult], dependencies=[Depends(require_csrf)])
async def discover_devices(
    payload: DiscoveryRequest,
    admin: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> list[DiscoveryResult]:
    results = []
    for host in payload.hosts:
        db.add(DeviceAuditEvent(
            device_name="Discovery", actor_id=admin.id, actor_name=admin.username,
            action="device.discovery", outcome="started",
            details=f"Read-only identity request to {host}:{payload.port}",
        ))
        db.commit()
        try:
            description, object_id = await identify_device(
                host, payload.port, payload.snmp_version, payload.community,
            )
            result = DiscoveryResult(
                host=host, success=True, message="Identity query succeeded",
                sys_description=description, sys_object_id=object_id,
                apc_enterprise=is_apc_enterprise(object_id),
            )
        except SnmpConnectionError as exc:
            result = DiscoveryResult(host=host, success=False, message=str(exc))
        db.add(DeviceAuditEvent(
            device_name="Discovery", actor_id=admin.id, actor_name=admin.username,
            action="device.discovery", outcome="success" if result.success else "failure",
            details=f"Identity request to {host}:{payload.port}: {result.message}",
        ))
        db.commit()
        results.append(result)
    return results


@router.get("", response_model=list[DeviceResponse])
def list_devices(
    _admin: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> list[DeviceResponse]:
    devices = db.scalars(select(ManagedDevice).order_by(ManagedDevice.id)).all()
    return [_response(device) for device in devices]


@router.get("/polling/status")
def polling_status(request: Request, _admin: Annotated[User, Depends(require_admin)]) -> dict[str, bool]:
    return {"running": not request.app.state.polling_task.done()}


@router.post(
    "",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_device(
    payload: DeviceCreateRequest,
    admin: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> DeviceResponse:
    try:
        encrypted = encrypt_community(payload.community)
    except DeviceSecretError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    device = ManagedDevice(
        name=payload.name,
        host=payload.host,
        port=payload.port,
        kind=payload.kind,
        model=payload.model,
        snmp_version=payload.snmp_version,
        community_encrypted=encrypted,
        connection_status="untested",
    )
    db.add(device)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A device already uses this host and port") from exc
    _record_event(db, device, admin, "device.add", "success", "Device connection settings added")
    db.commit()
    db.refresh(device)
    return _response(device)


@router.patch(
    "/{device_id}",
    response_model=DeviceResponse,
    dependencies=[Depends(require_csrf)],
)
def update_device(
    device_id: int,
    payload: DeviceUpdateRequest,
    admin: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> DeviceResponse:
    device = db.get(ManagedDevice, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Device not found")
    values = payload.model_dump(exclude_unset=True)
    community = values.pop("community", None)
    for key, value in values.items():
        if value is not None or key == "model":
            setattr(device, key, value)
    if community is not None:
        try:
            device.community_encrypted = encrypt_community(community)
        except DeviceSecretError as exc:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    device.connection_status = "untested"
    device.last_test_at = None
    device.sys_description = None
    device.sys_object_id = None
    device.last_check_source = None
    device.polling_enabled = False
    device.measurements_enabled = False
    device.measurements_at = None
    device.measurements_status = None
    device.measurements = None
    device.poll_revision += 1
    db.add(device)
    _record_event(db, device, admin, "device.update", "success", "Device settings updated; polling disabled")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A device already uses this host and port") from exc
    db.refresh(device)
    return _response(device)


@router.put(
    "/{device_id}/polling",
    response_model=DeviceResponse,
    dependencies=[Depends(require_csrf)],
)
def configure_polling(
    device_id: int,
    payload: PollingRequest,
    request: Request,
    admin: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> DeviceResponse:
    device = db.get(ManagedDevice, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Device not found")
    if payload.enabled:
        if request.app.state.polling_task.done():
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Identity polling is not running")
        try:
            decrypt_community(device.community_encrypted)
        except DeviceSecretError as exc:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    measurements_enabled = (
        (device.measurements_enabled if payload.measurements_enabled is None else payload.measurements_enabled)
        if payload.enabled else False
    )
    if measurements_enabled != device.measurements_enabled:
        device.measurements_at = None
        device.measurements_status = None
        device.measurements = None
        _record_event(
            db, device, admin, "device.measurements", "success",
            f"Read-only standard measurements {'enabled' if measurements_enabled else 'disabled'}",
        )
    device.measurements_enabled = measurements_enabled
    device.polling_enabled = payload.enabled
    device.poll_interval_seconds = payload.interval_seconds
    device.poll_revision += 1
    _record_event(
        db, device, admin, "device.polling", "success",
        f"Identity polling {'enabled' if payload.enabled else 'disabled'}; interval {payload.interval_seconds}s",
    )
    db.commit()
    db.refresh(device)
    return _response(device)


@router.delete(
    "/{device_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
def delete_device(
    device_id: int,
    admin: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    device = db.get(ManagedDevice, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Device not found")
    _record_event(db, device, admin, "device.delete", "success", "Device connection settings removed")
    db.delete(device)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{device_id}/test",
    response_model=ConnectionTestResponse,
    dependencies=[Depends(require_csrf)],
)
async def test_device_connection(
    device_id: int,
    payload: ConnectionTestRequest,
    admin: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> ConnectionTestResponse:
    device = db.get(ManagedDevice, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Device not found")
    try:
        community = decrypt_community(device.community_encrypted)
    except DeviceSecretError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc

    revision = device.poll_revision
    previous_check = device.last_test_at
    device_name = device.name
    host, port, version = device.host, device.port, device.snmp_version
    db.commit()
    try:
        description, object_id = await identify_device(
            host, port, version, community,
        )
    except SnmpConnectionError as exc:
        success, message = False, str(exc)
        description, object_id = None, None
    else:
        success, message = True, "Read-only system identity query succeeded"
    tested_at = datetime.now(timezone.utc)
    changed = db.execute(
        update(ManagedDevice)
        .where(
            ManagedDevice.id == device_id,
            ManagedDevice.poll_revision == revision,
            ManagedDevice.last_test_at == previous_check,
        )
        .values(
            connection_status="connected" if success else "failed",
            last_test_at=tested_at, last_check_source="manual",
            sys_description=description, sys_object_id=object_id,
        )
    )
    if changed.rowcount != 1:
        db.add(DeviceAuditEvent(
            device_name=device_name, actor_id=admin.id, actor_name=admin.username,
            action="device.connection_test", outcome="discarded",
            details="Identity result discarded because device settings or results changed",
        ))
        db.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, "Device settings or results changed during the test")
    _record_event(db, device, admin, "device.connection_test", "success" if success else "failure", message)
    db.commit()
    return ConnectionTestResponse(
        success=success,
        message=message,
        sys_description=description,
        sys_object_id=object_id,
        tested_at=tested_at,
    )


@router.get("/{device_id}/audit", response_model=list[DeviceAuditResponse])
def list_device_audit(
    device_id: int,
    _admin: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> list[DeviceAuditResponse]:
    if db.get(ManagedDevice, device_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Device not found")
    events = db.scalars(
        select(DeviceAuditEvent)
        .where(DeviceAuditEvent.device_id == device_id)
        .order_by(DeviceAuditEvent.id.desc())
        .limit(100)
    ).all()
    return [
        DeviceAuditResponse(
            id=event.id,
            device_name=event.device_name,
            actor_name=event.actor_name,
            action=event.action,
            outcome=event.outcome,
            details=event.details,
            created_at=event.created_at,
        )
        for event in events
    ]


@router.get("/audit", response_model=list[DeviceAuditResponse])
def list_device_audit_history(
    _admin: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> list[DeviceAuditResponse]:
    events = db.scalars(
        select(DeviceAuditEvent).order_by(DeviceAuditEvent.id.desc()).limit(100)
    ).all()
    return [
        DeviceAuditResponse(
            id=event.id,
            device_name=event.device_name,
            actor_name=event.actor_name,
            action=event.action,
            outcome=event.outcome,
            details=event.details,
            created_at=event.created_at,
        )
        for event in events
    ]
