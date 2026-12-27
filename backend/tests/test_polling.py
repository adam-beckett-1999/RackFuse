import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.device_secrets import encrypt_community
from app.drivers.apc import is_apc_enterprise
from app.drivers.snmp import SnmpConnectionError
from app.models import ManagedDevice
from app.polling import poll_due_devices, polling_loop


@pytest.fixture
def sessions(monkeypatch):
    monkeypatch.setenv("DEVICE_ENCRYPTION_KEY", Fernet.generate_key().decode())
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    yield factory
    Base.metadata.drop_all(engine)
    engine.dispose()


def add_device(sessions, name, enabled, last_test_at=None):
    with sessions() as db:
        device = ManagedDevice(
            name=name, host=name, port=161, kind="ups", snmp_version="v2c",
            community_encrypted=encrypt_community("example"), polling_enabled=enabled,
            poll_interval_seconds=60, last_test_at=last_test_at,
        )
        db.add(device)
        db.commit()
        return device.id


@pytest.mark.anyio
async def test_polling_only_queries_enabled_due_devices_and_records_failures(sessions, monkeypatch):
    now = datetime.now(timezone.utc)
    due = add_device(sessions, "due", True, now - timedelta(seconds=61))
    failed = add_device(sessions, "failed", True)
    not_due = add_device(sessions, "recent", True, now)
    disabled = add_device(sessions, "disabled", False)
    calls = []

    async def identify(host, _port, _version, _community):
        calls.append(host)
        if host == "failed":
            raise SnmpConnectionError("No SNMP response received")
        return "Example", "1.3.6.1.4.1.318.1"

    monkeypatch.setattr("app.polling.identify_device", identify)

    async def no_measurements(*_args):
        pytest.fail("identity-only polling must not request measurements")

    monkeypatch.setattr("app.polling.read_measurements", no_measurements)
    await poll_due_devices(sessions)
    assert calls == ["due", "failed"]
    with sessions() as db:
        assert db.get(ManagedDevice, due).connection_status == "connected"
        assert db.get(ManagedDevice, due).last_check_source == "poll"
        assert db.get(ManagedDevice, failed).connection_status == "failed"
        assert db.get(ManagedDevice, not_due).last_check_source is None
        assert db.get(ManagedDevice, disabled).last_check_source is None


@pytest.mark.anyio
async def test_measurements_are_persisted_only_with_separate_opt_in_and_cleared_on_failure(sessions, monkeypatch):
    device_id = add_device(sessions, "device", True)
    with sessions() as db:
        db.get(ManagedDevice, device_id).measurements_enabled = True
        db.commit()

    async def identify(*_args):
        return "Example", "1.3.6.1.4.1.318.1"

    async def read(_host, _port, _version, _community, _kind, allowed):
        assert allowed()
        return {"agent_uptime_ticks": 1200, "warnings": []}

    monkeypatch.setattr("app.polling.identify_device", identify)
    monkeypatch.setattr("app.polling.read_measurements", read)
    await poll_due_devices(sessions)
    with sessions() as db:
        device = db.get(ManagedDevice, device_id)
        assert device.measurements == {"agent_uptime_ticks": 1200, "warnings": []}
        assert device.measurements_status == "ok"
        assert device.measurements_at is not None
        device.last_test_at = None
        db.commit()

    async def fail(*_args):
        raise SnmpConnectionError("test failure")

    monkeypatch.setattr("app.polling.read_measurements", fail)
    await poll_due_devices(sessions)
    with sessions() as db:
        device = db.get(ManagedDevice, device_id)
        assert device.connection_status == "connected"
        assert device.measurements_status == "failed"
        assert device.measurements is None


@pytest.mark.anyio
async def test_measurements_are_discarded_when_consent_changes_in_flight(sessions, monkeypatch):
    device_id = add_device(sessions, "device", True)
    with sessions() as db:
        db.get(ManagedDevice, device_id).measurements_enabled = True
        db.commit()

    async def identify(*_args):
        return "Example", "1.3.6.1.4.1.318.1"

    async def read(_host, _port, _version, _community, _kind, allowed):
        assert allowed()
        with sessions() as db:
            device = db.get(ManagedDevice, device_id)
            device.measurements_enabled = False
            device.poll_revision += 1
            db.commit()
        assert not allowed()
        return {"agent_uptime_ticks": 1200, "warnings": []}

    monkeypatch.setattr("app.polling.identify_device", identify)
    monkeypatch.setattr("app.polling.read_measurements", read)
    await poll_due_devices(sessions)
    with sessions() as db:
        device = db.get(ManagedDevice, device_id)
        assert device.measurements is None
        assert device.last_test_at is None


@pytest.mark.anyio
async def test_poll_result_is_discarded_when_settings_change_in_flight(sessions, monkeypatch):
    device_id = add_device(sessions, "device", True)

    async def identify(*_args):
        with sessions() as db:
            device = db.get(ManagedDevice, device_id)
            device.polling_enabled = False
            device.poll_revision += 1
            db.commit()
        return "Old identity", "1.3.6.1.4.1.318.1"

    monkeypatch.setattr("app.polling.identify_device", identify)
    await poll_due_devices(sessions)
    with sessions() as db:
        device = db.get(ManagedDevice, device_id)
        assert device.polling_enabled is False
        assert device.sys_description is None
        assert device.last_test_at is None


@pytest.mark.anyio
async def test_polling_failure_when_key_is_lost_does_not_send_request(sessions, monkeypatch):
    device_id = add_device(sessions, "device", True)
    monkeypatch.setenv("DEVICE_ENCRYPTION_KEY", Fernet.generate_key().decode())

    async def identify(*_args):
        pytest.fail("unreadable credentials must not be sent")

    monkeypatch.setattr("app.polling.identify_device", identify)
    await poll_due_devices(sessions)
    with sessions() as db:
        device = db.get(ManagedDevice, device_id)
        assert device.connection_status == "failed"
        assert device.last_test_at is not None
        assert device.last_check_source == "poll"


@pytest.mark.anyio
async def test_worker_stops_and_logs_without_exposing_exception_text(sessions, monkeypatch):
    async def fail(_sessions):
        raise ValueError("sensitive exception text")

    messages = []
    monkeypatch.setattr("app.polling.logger.error", lambda message, *args: messages.append(message % args))
    monkeypatch.setattr("app.polling.poll_due_devices", fail)
    await polling_loop(sessions)
    assert messages == ["Identity polling stopped unexpectedly (ValueError)"]


@pytest.mark.anyio
async def test_worker_runs_repeatedly_and_cancels_cleanly(sessions, monkeypatch):
    observed = asyncio.Event()
    calls = 0

    async def poll(_sessions):
        nonlocal calls
        calls += 1
        if calls == 2:
            observed.set()

    monkeypatch.setattr("app.polling.poll_due_devices", poll)
    task = asyncio.create_task(polling_loop(sessions))
    try:
        await asyncio.wait_for(observed.wait(), timeout=3)
        assert calls == 2
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


def test_apc_enterprise_match_respects_oid_boundaries():
    assert is_apc_enterprise("1.3.6.1.4.1.318.1")
    assert is_apc_enterprise(".1.3.6.1.4.1.318")
    assert not is_apc_enterprise("1.3.6.1.4.1.3180.1")
    assert not is_apc_enterprise(None)
