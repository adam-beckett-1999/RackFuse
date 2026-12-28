"""Bounded, read-only RFC 3418, RFC 1628, and APC PowerNet measurements."""

import asyncio
from collections.abc import Callable

from pyasn1.type.univ import Integer
from pysnmp.error import PySnmpError
from pysnmp.hlapi.v1arch.asyncio import CommunityData, SnmpDispatcher, get_cmd, next_cmd
from pysnmp.proto.rfc1902 import TimeTicks
from pysnmp.proto.rfc1905 import EndOfMibView, NoSuchInstance, NoSuchObject

from app.drivers.snmp import SnmpConnectionError, create_target

UPTIME = "1.3.6.1.2.1.1.3.0"
UPS = "1.3.6.1.2.1.33.1"
PDU_2G_INPUT = "1.3.6.1.4.1.318.1.1.26.8.3.2.1"
PDU_2G_OUTLETS = "1.3.6.1.4.1.318.1.1.26.8.3.3.1"
MAX_OUTPUT_LINES = 8
MAX_PDU_OUTLETS = 24
MISSING = (NoSuchObject, NoSuchInstance, EndOfMibView)


class MeasurementCancelled(Exception):
    pass


async def read_measurements(
    host: str,
    port: int,
    version: str,
    community: str,
    kind: str,
    allowed: Callable[[], bool],
) -> dict[str, object]:
    dispatcher = SnmpDispatcher()
    try:
        if not allowed():
            raise MeasurementCancelled
        target = await create_target(host, port)
        auth = CommunityData(community, mpModel=0 if version == "v1" else 1)
        warnings: list[str] = []

        async def request(oid: str, *, next_value: bool = False):
            if not allowed():
                raise MeasurementCancelled
            try:
                error, status, _index, bindings = await asyncio.wait_for(
                    (next_cmd if next_value else get_cmd)(dispatcher, auth, target, (oid, None)),
                    timeout=3,
                )
            except TimeoutError as exc:
                raise SnmpConnectionError("No SNMP response received before timeout") from exc
            except OSError as exc:
                raise SnmpConnectionError("Unable to reach the SNMP endpoint") from exc
            except PySnmpError as exc:
                raise SnmpConnectionError("SNMP request failed") from exc
            if error is not None:
                raise SnmpConnectionError("No SNMP response received")
            # SNMPv1 reports an unsupported object through the PDU status.
            if status and version == "v1" and int(status) == 2:
                return None
            if status:
                raise SnmpConnectionError("The device rejected the read-only SNMP request")
            if len(bindings) != 1:
                raise SnmpConnectionError("The device returned an incomplete SNMP response")
            response_oid, value = bindings[0]
            if isinstance(value, MISSING):
                return None
            return tuple(int(part) for part in response_oid), value

        def number(value: object, label: str, minimum: int, maximum: int, *, ticks: bool = False) -> int | None:
            if (
                not isinstance(value, Integer)
                or value.tagSet != (TimeTicks.tagSet if ticks else Integer.tagSet)
                or not minimum <= int(value) <= maximum
            ):
                warnings.append(f"Invalid {label}")
                return None
            return int(value)

        async def scalar(oid: str, label: str, minimum: int, maximum: int) -> int | None:
            response = await request(oid)
            if response is None:
                return None
            response_oid, value = response
            if response_oid != tuple(int(part) for part in oid.split(".")):
                raise SnmpConnectionError("The device returned an unexpected SNMP object")
            return number(value, label, minimum, maximum, ticks=oid == UPTIME)

        uptime = await scalar(UPTIME, "agent uptime", 0, 4294967295)
        readings: dict[str, object] = {
            "agent_uptime_ticks": uptime,
            "battery_status": None,
            "battery_minutes": None,
            "battery_charge_percent": None,
            "battery_voltage_v": None,
            "battery_current_a": None,
            "output_source": None,
            "output_lines": [],
            "output_truncated": False,
            "warnings": warnings,
        }
        if kind != "ups":
            return readings

        for key, suffix, minimum, maximum, divisor in (
            ("battery_status", "2.1.0", 1, 4, 1),
            ("battery_minutes", "2.3.0", 1, 2147483647, 1),
            ("battery_charge_percent", "2.4.0", 0, 100, 1),
            ("battery_voltage_v", "2.5.0", 0, 2147483647, 10),
            ("battery_current_a", "2.6.0", -2147483648, 2147483647, 10),
            ("output_source", "4.1.0", 1, 7, 1),
        ):
            value = await scalar(f"{UPS}.{suffix}", key.replace("_", " "), minimum, maximum)
            readings[key] = value / divisor if value is not None and divisor != 1 else value

        lines: dict[int, dict[str, int | float | None]] = {}
        for key, column, maximum, divisor in (
            ("voltage_v", 2, 2147483647, 1),
            ("current_a", 3, 2147483647, 10),
            ("power_w", 4, 2147483647, 1),
            ("load_percent", 5, 200, 1),
        ):
            prefix = tuple(int(part) for part in f"{UPS}.4.4.1.{column}".split("."))
            previous = prefix
            for count in range(MAX_OUTPUT_LINES + 1):
                response = await request(".".join(map(str, previous)), next_value=True)
                if response is None:
                    break
                oid, raw = response
                if oid[:len(prefix)] != prefix:
                    break
                if len(oid) != len(prefix) + 1 or oid <= previous or oid[-1] < 1:
                    warnings.append(f"Invalid output {key.replace('_', ' ')} index")
                    break
                if count == MAX_OUTPUT_LINES:
                    readings["output_truncated"] = True
                    break
                index = oid[-1]
                line = lines.setdefault(index, {
                    "index": index, "voltage_v": None, "current_a": None,
                    "power_w": None, "load_percent": None,
                })
                value = number(raw, f"output {key.replace('_', ' ')}", 0, maximum)
                line[key] = value / divisor if value is not None and divisor != 1 else value
                previous = oid
        readings["output_lines"] = [lines[index] for index in sorted(lines)]
        
        # Read PDU 2G input phase metrics if device supports it
        if kind == "pdu":
            readings.update({
                "pdu_input_phases": [],
                "pdu_input_truncated": False,
                "pdu_outlets": [],
                "pdu_outlets_truncated": False,
            })
            
            # Read input phases (voltage, current, power per phase)
            phases: dict[int, dict[str, int | float | None]] = {}
            for key, column, maximum, divisor in (
                ("voltage_v", 2, 2147483647, 1),
                ("current_a", 3, 2147483647, 1),
                ("power_w", 4, 2147483647, 1),
            ):
                prefix = tuple(int(part) for part in f"{PDU_2G_INPUT}.{column}".split("."))
                previous = prefix
                for count in range(4):  # Max 3 phases (A, B, C) + 1 safety margin
                    response = await request(".".join(map(str, previous)), next_value=True)
                    if response is None:
                        break
                    oid, raw = response
                    if oid[:len(prefix)] != prefix:
                        break
                    if len(oid) != len(prefix) + 1 or oid <= previous or oid[-1] < 1:
                        warnings.append(f"Invalid PDU input {key.replace('_', ' ')} index")
                        break
                    index = oid[-1]
                    phase = phases.setdefault(index, {
                        "index": index, "voltage_v": None, "current_a": None, "power_w": None,
                    })
                    value = number(raw, f"PDU input {key.replace('_', ' ')}", 0, maximum)
                    phase[key] = value / divisor if value is not None and divisor != 1 else value
                    previous = oid
            readings["pdu_input_phases"] = [phases[idx] for idx in sorted(phases)]
            
            # Read outlets (voltage, current, power per outlet)
            outlets: dict[int, dict[str, int | float | None]] = {}
            for key, column, maximum, divisor in (
                ("voltage_v", 4, 2147483647, 1),
                ("current_a", 5, 2147483647, 1),
                ("power_w", 6, 2147483647, 1),
            ):
                prefix = tuple(int(part) for part in f"{PDU_2G_OUTLETS}.{column}".split("."))
                previous = prefix
                for count in range(MAX_PDU_OUTLETS + 1):
                    response = await request(".".join(map(str, previous)), next_value=True)
                    if response is None:
                        break
                    oid, raw = response
                    if oid[:len(prefix)] != prefix:
                        break
                    if len(oid) != len(prefix) + 1 or oid <= previous or oid[-1] < 1:
                        warnings.append(f"Invalid PDU outlet {key.replace('_', ' ')} index")
                        break
                    if count == MAX_PDU_OUTLETS:
                        readings["pdu_outlets_truncated"] = True
                        break
                    index = oid[-1]
                    outlet = outlets.setdefault(index, {
                        "index": index, "voltage_v": None, "current_a": None, "power_w": None,
                    })
                    value = number(raw, f"PDU outlet {key.replace('_', ' ')}", 0, maximum)
                    outlet[key] = value / divisor if value is not None and divisor != 1 else value
                    previous = oid
            readings["pdu_outlets"] = [outlets[idx] for idx in sorted(outlets)]
        
        return readings
    finally:
        dispatcher.close()
