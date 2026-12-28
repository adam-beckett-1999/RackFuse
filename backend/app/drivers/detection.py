"""APC device type detection based on SNMP sysObjectID."""

from typing import Literal, Optional

APC_ENTERPRISE_OID = "1.3.6.1.4.1.318"


def detect_apc_device_type(sys_object_id: str) -> Optional[Literal["ups", "pdu"]]:
    """
    Detect APC device type from sysObjectID.
    
    Args:
        sys_object_id: SNMP sysObjectID returned by device
    
    Returns:
        "ups" for APC UPS devices (PowerNet UPS branch)
        "pdu" for APC PDU devices (PowerNet PDU branches)
        None if not an APC device or type unknown
    
    Reference: APC PowerNet MIB 4.6.2
    """
    if not sys_object_id or not sys_object_id.startswith(APC_ENTERPRISE_OID):
        return None
    
    # Normalize OID format
    oid = sys_object_id.lstrip(".")
    
    # APC UPS: 1.3.6.1.4.1.318.1.1.1.* (PowerNet upsSystem)
    if oid.startswith("1.3.6.1.4.1.318.1.1.1"):
        return "ups"
    
    # APC PDU 2G: 1.3.6.1.4.1.318.1.1.26.8.3.* (PowerNet rPDU2)
    if oid.startswith("1.3.6.1.4.1.318.1.1.26.8.3"):
        return "pdu"
    
    # APC PDU 1G: 1.3.6.1.4.1.318.1.1.26.4.* (PowerNet rPDU1)
    if oid.startswith("1.3.6.1.4.1.318.1.1.26.4"):
        return "pdu"
    
    # APC device but unknown type
    return None


def is_apc_enterprise(object_id: str | None) -> bool:
    """Check if sysObjectID belongs to APC enterprise."""
    if not object_id:
        return False
    object_id = object_id.lstrip(".")
    return object_id == APC_ENTERPRISE_OID or object_id.startswith(APC_ENTERPRISE_OID + ".")
