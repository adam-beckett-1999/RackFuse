"""APC enterprise identification, not a device compatibility profile."""

# Schneider Electric PowerNet MIB 4.6.2: apc OBJECT IDENTIFIER ::= { enterprises 318 }.
APC_ENTERPRISE_OID = "1.3.6.1.4.1.318"


def is_apc_enterprise(object_id: str | None) -> bool:
    if not object_id:
        return False
    object_id = object_id.lstrip(".")
    return object_id == APC_ENTERPRISE_OID or object_id.startswith(APC_ENTERPRISE_OID + ".")
