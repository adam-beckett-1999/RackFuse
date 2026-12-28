"""Integration test: PDU device detection and measurement flow."""

import sys
from pathlib import Path

# Add backend to path
backend_path = Path(__file__).parent.parent
sys.path.insert(0, str(backend_path))

from app.drivers.detection import detect_apc_device_type


def test_device_type_detection():
    """Test APC device type detection from sysObjectID."""
    
    # Test cases: (sysObjectID, expected_type, description)
    test_cases = [
        # UPS devices
        ("1.3.6.1.4.1.318.1.1.1.1.1", "ups", "AP9640 UPS"),
        ("1.3.6.1.4.1.318.1.1.1.1.2", "ups", "AP9630 UPS"),
        ("1.3.6.1.4.1.318.1.1.1.5.1", "ups", "Smart-UPS variant"),
        
        # PDU 2G devices
        ("1.3.6.1.4.1.318.1.1.26.8.3.1.1", "pdu", "AP86xx PDU 2G"),
        ("1.3.6.1.4.1.318.1.1.26.8.3.2.1", "pdu", "AP88xx PDU 2G"),
        ("1.3.6.1.4.1.318.1.1.26.8.3", "pdu", "PDU 2G root"),
        
        # PDU 1G devices
        ("1.3.6.1.4.1.318.1.1.26.4.1.1", "pdu", "AP78xx PDU 1G"),
        ("1.3.6.1.4.1.318.1.1.26.4.2.1", "pdu", "AP79xx PDU 1G"),
        
        # Non-APC devices
        ("1.3.6.1.2.1", None, "Generic system"),
        ("1.3.6.1.4.1.9.1.1", None, "Cisco device"),
        ("", None, "Empty OID"),
        (None, None, "None OID"),
        
        # APC but unknown device
        ("1.3.6.1.4.1.318.1.2.1", None, "APC unknown subtree"),
        ("1.3.6.1.4.1.318.99.1", None, "APC unknown device"),
    ]
    
    print("\n" + "="*70)
    print("APC DEVICE TYPE DETECTION TEST")
    print("="*70)
    
    passed = 0
    failed = 0
    
    for oid, expected, description in test_cases:
        result = detect_apc_device_type(oid)
        status = "✓" if result == expected else "✗"
        
        if result == expected:
            passed += 1
            print(f"{status} PASS: {description}")
        else:
            failed += 1
            print(f"{status} FAIL: {description}")
            print(f"       OID: {oid}")
            print(f"       Expected: {expected}, Got: {result}")
    
    print("="*70)
    print(f"Results: {passed} passed, {failed} failed")
    print("="*70 + "\n")
    
    return failed == 0


if __name__ == "__main__":
    success = test_device_type_detection()
    sys.exit(0 if success else 1)
