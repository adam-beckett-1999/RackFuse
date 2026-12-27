import asyncio

import pytest
from pyasn1.codec.ber import decoder, encoder
from pyasn1.type.univ import ObjectIdentifier
from pysnmp.proto import api
from pysnmp.proto.rfc1902 import Integer32, TimeTicks
from pysnmp.proto.rfc1905 import EndOfMibView, NoSuchInstance

from app.device_secrets import DeviceSecretError, decrypt_community, encrypt_community
from app.devices import MeasurementsResponse
from app.drivers import measurements, snmp


@pytest.mark.parametrize(("version", "mp_model"), [("v1", 0), ("v2c", 1)])
@pytest.mark.anyio
async def test_identify_device_uses_single_read_only_standard_mib_get(
    monkeypatch, version, mp_model
):
    class Dispatcher:
        closed = False

        def close(self):
            self.closed = True

    dispatcher = Dispatcher()
    monkeypatch.setattr(snmp, "SnmpDispatcher", lambda: dispatcher)

    class Target:
        @staticmethod
        async def create(address, **kwargs):
            assert address == ("192.0.2.10", 161)
            assert kwargs == {"timeout": 2, "retries": 0}
            return object()

    monkeypatch.setattr(snmp, "UdpTransportTarget", Target)

    async def get_cmd(actual_dispatcher, community, _target, *bindings):
        assert actual_dispatcher is dispatcher
        assert community.communityName == "read-only"
        assert community.mpModel == mp_model
        assert bindings == (
            (snmp.SYS_DESCR_OID, None),
            (snmp.SYS_OBJECT_ID_OID, None),
        )
        return None, 0, 0, (
            (snmp.SYS_DESCR_OID, "Test UPS"),
            (snmp.SYS_OBJECT_ID_OID, "1.3.6.1.2.1"),
        )

    monkeypatch.setattr(snmp, "get_cmd", get_cmd)
    assert await snmp.identify_device("192.0.2.10", 161, version, "read-only") == (
        "Test UPS",
        "1.3.6.1.2.1",
    )
    assert dispatcher.closed


@pytest.mark.anyio
async def test_identify_device_rejects_invalid_identity_and_closes_dispatcher(monkeypatch):
    class Dispatcher:
        closed = False

        def close(self):
            self.closed = True

    dispatcher = Dispatcher()
    monkeypatch.setattr(snmp, "SnmpDispatcher", lambda: dispatcher)

    class Target:
        @staticmethod
        async def create(_address, **_kwargs):
            return object()

    monkeypatch.setattr(snmp, "UdpTransportTarget", Target)

    async def get_cmd(*_args):
        return None, 0, 0, (
            (snmp.SYS_DESCR_OID, "Example"),
            (snmp.SYS_OBJECT_ID_OID, "not-an-object-id"),
        )

    monkeypatch.setattr(snmp, "get_cmd", get_cmd)
    with pytest.raises(snmp.SnmpConnectionError, match="invalid SNMP identity"):
        await snmp.identify_device("192.0.2.10", 161, "v2c", "read-only")
    assert dispatcher.closed


def test_device_community_is_encrypted_and_requires_the_correct_key(monkeypatch):
    from cryptography.fernet import Fernet

    key = Fernet.generate_key().decode()
    monkeypatch.setenv("DEVICE_ENCRYPTION_KEY", key)
    encrypted = encrypt_community("sensitive community")
    assert encrypted != "sensitive community"
    assert decrypt_community(encrypted) == "sensitive community"
    monkeypatch.setenv("DEVICE_ENCRYPTION_KEY", Fernet.generate_key().decode())
    with pytest.raises(DeviceSecretError, match="Unable to decrypt"):
        decrypt_community(encrypted)


@pytest.mark.parametrize("version", ["v1", "v2c"])
@pytest.mark.anyio
async def test_measurements_detect_capabilities_and_preserve_units(monkeypatch, version):
    class Dispatcher:
        closed = False

        def close(self):
            self.closed = True

    dispatcher = Dispatcher()
    monkeypatch.setattr(measurements, "SnmpDispatcher", lambda: dispatcher)

    async def target(*_args):
        return object()

    monkeypatch.setattr(measurements, "create_target", target)
    ups = measurements.UPS
    values = {
        measurements.UPTIME: TimeTicks(12345),
        f"{ups}.2.1.0": Integer32(2),
        f"{ups}.2.4.0": Integer32(0),
        f"{ups}.2.5.0": Integer32(245),
        f"{ups}.2.6.0": Integer32(-5),
        f"{ups}.4.1.0": Integer32(5),
        f"{ups}.4.4.1.2.2": Integer32(230),
        f"{ups}.4.4.1.2.7": Integer32(231),
        f"{ups}.4.4.1.3.2": Integer32(17),
        f"{ups}.4.4.1.4.7": Integer32(101),
        f"{ups}.4.4.1.5.2": Integer32(150),
        f"{ups}.4.4.1.5.7": Integer32(201),
    }

    async def get_cmd(_dispatcher, auth, _target, binding):
        assert auth.mpModel == (0 if version == "v1" else 1)
        oid = binding[0]
        if oid not in values:
            if version == "v1":
                return None, 2, 1, ()
            return None, 0, 0, ((ObjectIdentifier(oid), NoSuchInstance()),)
        return None, 0, 0, ((ObjectIdentifier(oid), values[oid]),)

    async def next_cmd(_dispatcher, _auth, _target, binding):
        oid = tuple(map(int, binding[0].split(".")))
        candidates = sorted(tuple(map(int, key.split("."))) for key in values if tuple(map(int, key.split("."))) > oid)
        if not candidates:
            return None, 0, 0, ((ObjectIdentifier(oid), EndOfMibView()),)
        next_oid = candidates[0]
        return None, 0, 0, ((ObjectIdentifier(next_oid), values[".".join(map(str, next_oid))]),)

    monkeypatch.setattr(measurements, "get_cmd", get_cmd)
    monkeypatch.setattr(measurements, "next_cmd", next_cmd)
    result = await measurements.read_measurements("host", 161, version, "read-only", "ups", lambda: True)
    assert result["agent_uptime_ticks"] == 12345
    assert result["battery_minutes"] is None
    assert result["battery_charge_percent"] == 0
    assert result["battery_voltage_v"] == 24.5
    assert result["battery_current_a"] == -0.5
    assert result["output_lines"] == [
        {"index": 2, "voltage_v": 230, "current_a": 1.7, "power_w": None, "load_percent": 150},
        {"index": 7, "voltage_v": 231, "current_a": None, "power_w": 101, "load_percent": None},
    ]
    assert result["warnings"] == ["Invalid output load percent"]
    assert dispatcher.closed


@pytest.mark.anyio
async def test_measurements_stop_sending_requests_when_consent_is_revoked(monkeypatch):
    class Dispatcher:
        def close(self):
            pass

    async def target(*_args):
        return object()

    calls = []

    async def get_cmd(_dispatcher, _auth, _target, binding):
        calls.append(binding)
        return None, 0, 0, ((ObjectIdentifier(binding[0]), TimeTicks(10)),)

    monkeypatch.setattr(measurements, "SnmpDispatcher", Dispatcher)
    monkeypatch.setattr(measurements, "create_target", target)
    monkeypatch.setattr(measurements, "get_cmd", get_cmd)
    with pytest.raises(measurements.MeasurementCancelled):
        await measurements.read_measurements("host", 161, "v2c", "read-only", "ups", lambda: not calls)
    assert len(calls) == 1


@pytest.mark.anyio
async def test_measurements_limit_output_walk_and_report_truncation(monkeypatch):
    class Dispatcher:
        def close(self):
            pass

    async def target(*_args):
        return object()

    async def get_cmd(_dispatcher, _auth, _target, binding):
        return None, 2, 1, ()

    async def next_cmd(_dispatcher, _auth, _target, binding):
        prefix = f"{measurements.UPS}.4.4.1.2"
        oid = binding[0]
        if oid == prefix:
            index = 1
        elif oid.startswith(f"{prefix}."):
            index = int(oid.rsplit(".", 1)[1]) + 1
        else:
            return None, 2, 1, ()
        return None, 0, 0, ((ObjectIdentifier(f"{prefix}.{index}"), Integer32(230)),)

    monkeypatch.setattr(measurements, "SnmpDispatcher", Dispatcher)
    monkeypatch.setattr(measurements, "create_target", target)
    monkeypatch.setattr(measurements, "get_cmd", get_cmd)
    monkeypatch.setattr(measurements, "next_cmd", next_cmd)
    result = await measurements.read_measurements("host", 161, "v1", "read-only", "ups", lambda: True)
    assert result["output_truncated"] is True
    assert len(result["output_lines"]) == 8
    assert result["agent_uptime_ticks"] is None


@pytest.mark.anyio
async def test_measurement_transport_errors_are_not_reported_as_unsupported(monkeypatch):
    class Dispatcher:
        def close(self):
            pass

    async def target(*_args):
        return object()

    async def get_cmd(*_args):
        return "request timed out", 0, 0, ()

    monkeypatch.setattr(measurements, "SnmpDispatcher", Dispatcher)
    monkeypatch.setattr(measurements, "create_target", target)
    monkeypatch.setattr(measurements, "get_cmd", get_cmd)
    with pytest.raises(snmp.SnmpConnectionError, match="No SNMP response"):
        await measurements.read_measurements("host", 161, "v2c", "read-only", "pdu", lambda: True)


@pytest.mark.parametrize(("version", "protocol"), [("v1", 0), ("v2c", 1)])
@pytest.mark.anyio
async def test_measurements_over_loopback_snmp_wire_protocol(version, protocol):
    module = api.PROTOCOL_MODULES[protocol]
    data = {
        tuple(map(int, measurements.UPTIME.split("."))): TimeTicks(500),
        tuple(map(int, f"{measurements.UPS}.2.4.0".split("."))): Integer32(95),
        tuple(map(int, f"{measurements.UPS}.4.4.1.4.3".split("."))): Integer32(150),
    }
    requests = []

    class Agent(asyncio.DatagramProtocol):
        def connection_made(self, transport):
            self.transport = transport

        def datagram_received(self, packet, address):
            message, _ = decoder.decode(packet, asn1Spec=module.Message())
            request = module.apiMessage.get_pdu(message)
            oid, _ = module.apiPDU.get_varbinds(request)[0]
            oid = tuple(oid)
            requests.append(request.tagSet)
            response = module.apiMessage.get_response(message)
            response_pdu = module.apiMessage.get_pdu(response)
            if request.tagSet == module.GetNextRequestPDU.tagSet:
                choices = sorted(key for key in data if key > oid)
                selected = choices[0] if choices else None
            else:
                assert request.tagSet == module.GetRequestPDU.tagSet
                selected = oid if oid in data else None
            if selected is None and version == "v1":
                module.apiPDU.set_error_status(response_pdu, 2)
                module.apiPDU.set_error_index(response_pdu, 1)
            elif selected is None:
                missing = EndOfMibView() if request.tagSet == module.GetNextRequestPDU.tagSet else NoSuchInstance()
                module.apiPDU.set_varbinds(response_pdu, [(ObjectIdentifier(oid), missing)])
            else:
                module.apiPDU.set_varbinds(response_pdu, [(ObjectIdentifier(selected), data[selected])])
            self.transport.sendto(encoder.encode(response), address)

    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(Agent, local_addr=("127.0.0.1", 0))
    try:
        port = transport.get_extra_info("sockname")[1]
        result = await measurements.read_measurements("127.0.0.1", port, version, "example", "ups", lambda: True)
    finally:
        transport.close()
    assert result["agent_uptime_ticks"] == 500
    assert result["battery_charge_percent"] == 95
    assert result["battery_minutes"] is None
    assert result["output_lines"] == [
        {"index": 3, "voltage_v": None, "current_a": None, "power_w": 150, "load_percent": None},
    ]
    assert MeasurementsResponse.model_validate(result).output_lines[0].power_w == 150
    assert set(requests) == {module.GetRequestPDU.tagSet, module.GetNextRequestPDU.tagSet}
