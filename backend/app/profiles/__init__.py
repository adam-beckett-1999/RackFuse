"""APC device profiles for SNMP capability detection."""

import yaml
from pathlib import Path

PROFILES_DIR = Path(__file__).parent


def load_profile(device_type: str) -> dict:
    """Load a device profile by type (e.g., 'apc_pdu_2g')."""
    profile_path = PROFILES_DIR / f"{device_type}.yaml"
    if not profile_path.exists():
        raise ValueError(f"Profile not found: {device_type}")
    
    with open(profile_path, "r") as f:
        return yaml.safe_load(f)


def list_profiles() -> list[str]:
    """List all available device profiles."""
    return [p.stem for p in PROFILES_DIR.glob("*.yaml")]
