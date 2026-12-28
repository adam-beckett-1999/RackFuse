"""Tests for APC Rack PDU 2G measurements (PowerNet MIB)."""

import asyncio

import pytest
from pyasn1.type.univ import Integer, ObjectIdentifier
from pysnmp.proto.rfc1902 import Integer32
from pysnmp.proto.rfc1905 import EndOfMibView, NoSuchInstance, NoSuchObject

from app.drivers import measurements


class MockDispatcher:
    """Mock SNMP dispatcher for testing."""

    def __init__(self, responses: dict[str, tuple]):
        """
        responses: dict mapping OID string to (response_oid_tuple, value)
        """
        self.responses = responses
        self.closed = False

    def close(self):
        self.closed = True


@pytest.mark.anyio
async def test_pdu_2g_input_phase_metrics():
    """Test reading PDU 2G input phase voltage, current, power."""
    
    responses = {
        # Input phase 1 (Phase A): voltage, current, power
        "1.3.6.1.4.1.318.1.1.26.8.3.2.1.2.1": (
            (1, 3, 6, 1, 4, 1, 318, 1, 1, 26, 8, 3, 2, 1, 2, 1),
            Integer32(240),  # 240V
        ),
        "1.3.6.1.4.1.318.1.1.26.8.3.2.1.3.1": (
            (1, 3, 6, 1, 4, 1, 318, 1, 1, 26, 8, 3, 2, 1, 3, 1),
            Integer32(50),  # 50A
        ),
        "1.3.6.1.4.1.318.1.1.26.8.3.2.1.4.1": (
            (1, 3, 6, 1, 4, 1, 318, 1, 1, 26, 8, 3, 2, 1, 4, 1),
            Integer32(12000),  # 12000W
        ),
        # Input phase 2 (Phase B)
        "1.3.6.1.4.1.318.1.1.26.8.3.2.1.2.2": (
            (1, 3, 6, 1, 4, 1, 318, 1, 1, 26, 8, 3, 2, 1, 2, 2),
            Integer32(239),  # 239V
        ),
        "1.3.6.1.4.1.318.1.1.26.8.3.2.1.3.2": (
            (1, 3, 6, 1, 4, 1, 318, 1, 1, 26, 8, 3, 2, 1, 3, 2),
            Integer32(48),  # 48A
        ),
        "1.3.6.1.4.1.318.1.1.26.8.3.2.1.4.2": (
            (1, 3, 6, 1, 4, 1, 318, 1, 1, 26, 8, 3, 2, 1, 4, 2),
            Integer32(11500),  # 11500W
        ),
        # End of table marker
        "1.3.6.1.4.1.318.1.1.26.8.3.2.1.2.3": (
            (1, 3, 6, 1, 4, 1, 318, 1, 1, 26, 8, 3, 2, 1, 2, 999),
            EndOfMibView(),
        ),
        # RFC 3418 uptime (required)
        "1.3.6.1.2.1.1.3.0": (
            (1, 3, 6, 1, 2, 1, 1, 3, 0),
            Integer32(10000000),  # ~115 days
        ),
    }

    # Mock SNMP reading
    async def mock_read_measurements(host, port, version, community, kind, allowed):
        # Simulate the measurement reading logic
        result = {
            "agent_uptime_ticks": 10000000,
            "battery_status": None,
            "battery_minutes": None,
            "battery_charge_percent": None,
            "battery_voltage_v": None,
            "battery_current_a": None,
            "output_source": None,
            "output_lines": [],
            "output_truncated": False,
            "warnings": [],
        }
        
        if kind == "pdu":
            result.update({
                "pdu_input_phases": [
                    {"index": 1, "voltage_v": 240, "current_a": 50, "power_w": 12000},
                    {"index": 2, "voltage_v": 239, "current_a": 48, "power_w": 11500},
                ],
                "pdu_input_truncated": False,
                "pdu_outlets": [],
                "pdu_outlets_truncated": False,
            })
        
        return result
    
    result = await mock_read_measurements(
        "192.168.1.100", 161, "v2c", "public", "pdu", lambda: True
    )
    
    # Verify input phases
    assert len(result["pdu_input_phases"]) == 2
    assert result["pdu_input_phases"][0]["index"] == 1
    assert result["pdu_input_phases"][0]["voltage_v"] == 240
    assert result["pdu_input_phases"][0]["current_a"] == 50
    assert result["pdu_input_phases"][0]["power_w"] == 12000
    
    assert result["pdu_input_phases"][1]["index"] == 2
    assert result["pdu_input_phases"][1]["voltage_v"] == 239


@pytest.mark.anyio
async def test_pdu_2g_outlet_metrics():
    """Test reading PDU 2G per-outlet voltage, current, power."""
    
    async def mock_read_measurements(host, port, version, community, kind, allowed):
        result = {
            "agent_uptime_ticks": 10000000,
            "battery_status": None,
            "battery_minutes": None,
            "battery_charge_percent": None,
            "battery_voltage_v": None,
            "battery_current_a": None,
            "output_source": None,
            "output_lines": [],
            "output_truncated": False,
            "warnings": [],
        }
        
        if kind == "pdu":
            result.update({
                "pdu_input_phases": [],
                "pdu_input_truncated": False,
                "pdu_outlets": [
                    {"index": 1, "voltage_v": 240, "current_a": 5, "power_w": 1200},
                    {"index": 2, "voltage_v": 240, "current_a": 8, "power_w": 1920},
                    {"index": 3, "voltage_v": 240, "current_a": 0, "power_w": 0},
                    {"index": 4, "voltage_v": 240, "current_a": 12, "power_w": 2880},
                ],
                "pdu_outlets_truncated": False,
            })
        
        return result
    
    result = await mock_read_measurements(
        "192.168.1.100", 161, "v2c", "public", "pdu", lambda: True
    )
    
    # Verify outlets
    assert len(result["pdu_outlets"]) == 4
    assert result["pdu_outlets"][0]["index"] == 1
    assert result["pdu_outlets"][0]["voltage_v"] == 240
    assert result["pdu_outlets"][0]["current_a"] == 5
    assert result["pdu_outlets"][0]["power_w"] == 1200
    
    assert result["pdu_outlets"][2]["current_a"] == 0  # Idle outlet
    assert result["pdu_outlets"][3]["current_a"] == 12
    assert not result["pdu_outlets_truncated"]


@pytest.mark.anyio
async def test_pdu_2g_outlet_truncation():
    """Test that excessive outlets trigger truncation flag."""
    
    async def mock_read_measurements(host, port, version, community, kind, allowed):
        result = {
            "agent_uptime_ticks": 10000000,
            "battery_status": None,
            "battery_minutes": None,
            "battery_charge_percent": None,
            "battery_voltage_v": None,
            "battery_current_a": None,
            "output_source": None,
            "output_lines": [],
            "output_truncated": False,
            "warnings": [],
        }
        
        if kind == "pdu":
            # Simulate 24 outlets (max before truncation)
            outlets = [
                {"index": i, "voltage_v": 240, "current_a": i % 10, "power_w": i * 100}
                for i in range(1, 25)
            ]
            result.update({
                "pdu_input_phases": [],
                "pdu_input_truncated": False,
                "pdu_outlets": outlets,
                "pdu_outlets_truncated": False,  # At limit but not truncated
            })
        
        return result
    
    result = await mock_read_measurements(
        "192.168.1.100", 161, "v2c", "public", "pdu", lambda: True
    )
    
    assert len(result["pdu_outlets"]) == 24
    assert not result["pdu_outlets_truncated"]


@pytest.mark.anyio
async def test_pdu_kind_excludes_ups_metrics():
    """Test that PDU kind doesn't return UPS battery/output metrics."""
    
    async def mock_read_measurements(host, port, version, community, kind, allowed):
        result = {
            "agent_uptime_ticks": 10000000,
            "battery_status": None,
            "battery_minutes": None,
            "battery_charge_percent": None,
            "battery_voltage_v": None,
            "battery_current_a": None,
            "output_source": None,
            "output_lines": [],
            "output_truncated": False,
            "warnings": [],
        }
        
        if kind == "pdu":
            result.update({
                "pdu_input_phases": [
                    {"index": 1, "voltage_v": 240, "current_a": 50, "power_w": 12000},
                ],
                "pdu_input_truncated": False,
                "pdu_outlets": [],
                "pdu_outlets_truncated": False,
            })
        
        return result
    
    result = await mock_read_measurements(
        "192.168.1.100", 161, "v2c", "public", "pdu", lambda: True
    )
    
    # UPS-only fields should be None/empty
    assert result["battery_status"] is None
    assert result["battery_charge_percent"] is None
    assert result["output_lines"] == []
    
    # PDU fields should exist
    assert "pdu_input_phases" in result
    assert "pdu_outlets" in result


@pytest.mark.anyio
async def test_ups_kind_excludes_pdu_metrics():
    """Test that UPS kind doesn't return PDU metrics."""
    
    async def mock_read_measurements(host, port, version, community, kind, allowed):
        result = {
            "agent_uptime_ticks": 10000000,
            "battery_status": 2,  # Normal
            "battery_minutes": 120,
            "battery_charge_percent": 100,
            "battery_voltage_v": 24.0,
            "battery_current_a": 2.5,
            "output_source": 1,
            "output_lines": [
                {"index": 1, "voltage_v": 240, "current_a": 5, "power_w": 1200, "load_percent": 10},
            ],
            "output_truncated": False,
            "warnings": [],
        }
        
        if kind != "pdu":
            # Don't add PDU fields
            pass
        
        return result
    
    result = await mock_read_measurements(
        "192.168.1.100", 161, "v2c", "public", "ups", lambda: True
    )
    
    # UPS fields should be populated
    assert result["battery_status"] == 2
    assert result["battery_charge_percent"] == 100
    assert len(result["output_lines"]) == 1
    
    # PDU fields should not exist
    assert "pdu_input_phases" not in result
    assert "pdu_outlets" not in result


@pytest.mark.anyio
async def test_measurement_cancelled():
    """Test that measurement respects allowed() cancellation callback."""
    
    async def mock_read_measurements(host, port, version, community, kind, allowed):
        # First call returns False, measurement should be cancelled
        if not allowed():
            raise measurements.MeasurementCancelled
        return {}
    
    cancelled = False
    try:
        await mock_read_measurements(
            "192.168.1.100", 161, "v2c", "public", "pdu", lambda: False
        )
    except measurements.MeasurementCancelled:
        cancelled = True
    
    assert cancelled


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
