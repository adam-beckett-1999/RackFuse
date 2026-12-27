"""Single-process, separately opted-in read-only SNMP polling."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.device_secrets import DeviceSecretError, decrypt_community
from app.drivers.measurements import MeasurementCancelled, read_measurements
from app.drivers.snmp import SnmpConnectionError, identify_device
from app.models import ManagedDevice

logger = logging.getLogger(__name__)


async def poll_due_devices(sessions: sessionmaker[Session]) -> None:
    now = datetime.now(timezone.utc)
    with sessions() as db:
        devices = db.scalars(
            select(ManagedDevice).where(ManagedDevice.polling_enabled.is_(True))
        ).all()
        snapshots = [
            (
                device.id, device.host, device.port, device.snmp_version,
                device.community_encrypted, device.poll_revision, device.last_test_at,
                device.kind, device.measurements_enabled,
            )
            for device in devices
            if device.last_test_at is None
            or now >= device.last_test_at.replace(tzinfo=timezone.utc)
            + timedelta(seconds=device.poll_interval_seconds)
        ]

    for device_id, host, port, version, encrypted, revision, previous_check, kind, measurements_enabled in snapshots:
        # Do not start a later queued request if it was disabled or edited meanwhile.
        with sessions() as db:
            current = db.get(ManagedDevice, device_id)
            if (
                current is None or not current.polling_enabled
                or current.poll_revision != revision or current.last_test_at != previous_check
            ):
                continue
        community: str | None = None
        result: dict[str, object]
        try:
            community = decrypt_community(encrypted)
            description, object_id = await identify_device(host, port, version, community)
            result = {
                "connection_status": "connected",
                "sys_description": description,
                "sys_object_id": object_id,
            }
        except (SnmpConnectionError, DeviceSecretError):
            result = {
                "connection_status": "failed",
                "sys_description": None,
                "sys_object_id": None,
            }
        if measurements_enabled:
            readings = None
            measurement_status = "failed"
            measurement_started_at = datetime.now(timezone.utc)
            if community is not None and result["connection_status"] == "connected":
                def allowed() -> bool:
                    with sessions() as db:
                        current = db.get(ManagedDevice, device_id)
                        return bool(
                            current is not None and current.polling_enabled
                            and current.measurements_enabled and current.poll_revision == revision
                            and current.last_test_at == previous_check
                        )

                try:
                    readings = await read_measurements(host, port, version, community, kind, allowed)
                    measurement_status = "partial" if readings["warnings"] else "ok"
                except MeasurementCancelled:
                    continue
                except SnmpConnectionError:
                    pass
            result.update({
                "measurements": readings,
                "measurements_status": measurement_status,
                "measurements_at": measurement_started_at,
            })
        with sessions() as db:
            db.execute(
                update(ManagedDevice)
                .where(
                    ManagedDevice.id == device_id,
                    ManagedDevice.polling_enabled.is_(True),
                    ManagedDevice.poll_revision == revision,
                    ManagedDevice.last_test_at == previous_check,
                )
                .values(**result, last_test_at=datetime.now(timezone.utc), last_check_source="poll")
            )
            db.commit()


async def polling_loop(sessions: sessionmaker[Session]) -> None:
    while True:
        try:
            await poll_due_devices(sessions)
        except SQLAlchemyError:
            logger.error("Identity polling stopped due to a database error")
            return
        except Exception as exc:
            logger.error("Identity polling stopped unexpectedly (%s)", type(exc).__name__)
            return
        await asyncio.sleep(1)
