"""Device manager module - handles MAC blocking/unblocking via iptables."""

import json
import subprocess
import re
import logging
from pathlib import Path
from datetime import datetime

from config import NETWORK_INTERFACE, DB_PATH

logger = logging.getLogger(__name__)


class DeviceManager:
    """Manages network devices - tracks, blocks, and unblocks by MAC address."""

    def __init__(self):
        self.db_path = Path(DB_PATH)
        self.devices = self._load_db()

    def _load_db(self) -> dict:
        """Load device database from JSON file."""
        if self.db_path.exists():
            try:
                with open(self.db_path, "r") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                logger.warning("Failed to load device DB, starting fresh.")
        return {}

    def _save_db(self):
        """Save device database to JSON file."""
        with open(self.db_path, "w") as f:
            json.dump(self.devices, f, indent=2, ensure_ascii=False)

    def _run_cmd(self, cmd: list[str]) -> tuple[bool, str]:
        """Run a shell command and return (success, output)."""
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                return True, result.stdout.strip()
            return False, result.stderr.strip()
        except subprocess.TimeoutExpired:
            return False, "Command timed out"
        except Exception as e:
            return False, str(e)

    def _is_valid_mac(self, mac: str) -> bool:
        """Validate MAC address format."""
        pattern = r"^([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})$"
        return bool(re.match(pattern, mac))

    def _normalize_mac(self, mac: str) -> str:
        """Normalize MAC address to uppercase with colons."""
        mac = mac.upper().replace("-", ":")
        return mac

    def get_connected_devices(self) -> list[dict]:
        """Get list of currently connected devices from ARP table."""
        success, output = self._run_cmd(["ip", "neigh", "show"])
        if not success:
            # Fallback to arp command
            success, output = self._run_cmd(["arp", "-a"])
            if not success:
                return []

        devices = []
        for line in output.split("\n"):
            if not line.strip():
                continue
            # Parse 'ip neigh show' output: IP dev IFACE lladdr MAC STATE
            parts = line.split()
            if "lladdr" in parts:
                idx = parts.index("lladdr")
                if idx + 1 < len(parts):
                    ip = parts[0]
                    mac = self._normalize_mac(parts[idx + 1])
                    state = parts[-1] if parts[-1] in ("REACHABLE", "STALE", "DELAY", "PROBE") else "UNKNOWN"
                    
                    # Get device name from our database
                    name = self.devices.get(mac, {}).get("name", "")
                    blocked = self.devices.get(mac, {}).get("blocked", False)

                    devices.append({
                        "ip": ip,
                        "mac": mac,
                        "state": state,
                        "name": name,
                        "blocked": blocked,
                    })

        return devices

    def block_device(self, mac: str) -> tuple[bool, str]:
        """Block a device by MAC address using iptables."""
        if not self._is_valid_mac(mac):
            return False, f"Invalid MAC address: {mac}"

        mac = self._normalize_mac(mac)

        # Check if already blocked
        if self.devices.get(mac, {}).get("blocked", False):
            return False, f"Device {mac} is already blocked."

        # Add iptables rules to block the MAC
        # Block FORWARD chain (device can't access internet)
        cmd_forward = [
            "iptables", "-I", "FORWARD", "-m", "mac",
            "--mac-source", mac, "-j", "DROP"
        ]
        # Block INPUT chain (device can't access router)
        cmd_input = [
            "iptables", "-I", "INPUT", "-m", "mac",
            "--mac-source", mac, "-j", "DROP"
        ]

        success, msg = self._run_cmd(cmd_forward)
        if not success:
            return False, f"Failed to block FORWARD: {msg}"

        success, msg = self._run_cmd(cmd_input)
        if not success:
            # Rollback forward rule
            self._run_cmd([
                "iptables", "-D", "FORWARD", "-m", "mac",
                "--mac-source", mac, "-j", "DROP"
            ])
            return False, f"Failed to block INPUT: {msg}"

        # Update database
        if mac not in self.devices:
            self.devices[mac] = {"name": "", "blocked": False}
        self.devices[mac]["blocked"] = True
        self.devices[mac]["blocked_at"] = datetime.now().isoformat()
        self._save_db()

        name = self.devices[mac].get("name", mac)
        return True, f"Blocked device: {name} ({mac})"

    def unblock_device(self, mac: str) -> tuple[bool, str]:
        """Unblock a device by MAC address."""
        if not self._is_valid_mac(mac):
            return False, f"Invalid MAC address: {mac}"

        mac = self._normalize_mac(mac)

        if not self.devices.get(mac, {}).get("blocked", False):
            return False, f"Device {mac} is not blocked."

        # Remove iptables rules
        cmd_forward = [
            "iptables", "-D", "FORWARD", "-m", "mac",
            "--mac-source", mac, "-j", "DROP"
        ]
        cmd_input = [
            "iptables", "-D", "INPUT", "-m", "mac",
            "--mac-source", mac, "-j", "DROP"
        ]

        self._run_cmd(cmd_forward)
        self._run_cmd(cmd_input)

        # Update database
        self.devices[mac]["blocked"] = False
        self.devices[mac]["unblocked_at"] = datetime.now().isoformat()
        self._save_db()

        name = self.devices[mac].get("name", mac)
        return True, f"Unblocked device: {name} ({mac})"

    def set_device_name(self, mac: str, name: str) -> tuple[bool, str]:
        """Set a friendly name for a device."""
        if not self._is_valid_mac(mac):
            return False, f"Invalid MAC address: {mac}"

        mac = self._normalize_mac(mac)

        if mac not in self.devices:
            self.devices[mac] = {"name": "", "blocked": False}
        self.devices[mac]["name"] = name
        self._save_db()

        return True, f"Set name for {mac}: {name}"

    def get_blocked_devices(self) -> list[dict]:
        """Get list of currently blocked devices."""
        blocked = []
        for mac, info in self.devices.items():
            if info.get("blocked", False):
                blocked.append({
                    "mac": mac,
                    "name": info.get("name", ""),
                    "blocked_at": info.get("blocked_at", ""),
                })
        return blocked

    def restore_rules(self):
        """Restore iptables rules from database (call on startup)."""
        restored = 0
        for mac, info in self.devices.items():
            if info.get("blocked", False):
                self._run_cmd([
                    "iptables", "-I", "FORWARD", "-m", "mac",
                    "--mac-source", mac, "-j", "DROP"
                ])
                self._run_cmd([
                    "iptables", "-I", "INPUT", "-m", "mac",
                    "--mac-source", mac, "-j", "DROP"
                ])
                restored += 1
        logger.info(f"Restored {restored} blocking rules.")
