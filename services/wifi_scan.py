"""Wi-Fi scanning and parsing logic for Windows networks."""

from __future__ import annotations

import ctypes
import re
import sys
import time
from ctypes import wintypes

from models.network import NetworkRecord
from utils.subprocess_utils import run_bounded_command

ALL_WIFI_INTERFACES = "All Wi-Fi interfaces"

RESCAN_SETTLE_SECONDS = 2.0
MAX_WLAN_INTERFACES = 16
WLAN_API_VERSION = 2


class _Guid(ctypes.Structure):
    _fields_ = [
        ("data1", wintypes.DWORD),
        ("data2", wintypes.WORD),
        ("data3", wintypes.WORD),
        ("data4", ctypes.c_ubyte * 8),
    ]


class _WlanInterfaceInfo(ctypes.Structure):
    _fields_ = [
        ("guid", _Guid),
        ("description", ctypes.c_wchar * 256),
        ("state", wintypes.DWORD),
    ]


class _WlanInterfaceInfoList(ctypes.Structure):
    _fields_ = [
        ("count", wintypes.DWORD),
        ("index", wintypes.DWORD),
        ("items", _WlanInterfaceInfo * MAX_WLAN_INTERFACES),
    ]


def request_wifi_rescan() -> bool:
    """Ask Windows to refresh nearby networks before they are listed.

    ``netsh wlan show networks`` only returns Windows' cached scan results, which
    often contain just the connected network. This triggers a fresh scan on every
    wireless interface through the WLAN API and briefly waits for it to settle.

    Returns:
        True if a scan was requested on at least one interface, else False.
    """
    if not sys.platform.startswith("win"):
        return False
    try:
        wlanapi = ctypes.WinDLL("wlanapi")
    except OSError:
        return False

    handle = wintypes.HANDLE()
    negotiated_version = wintypes.DWORD()
    if wlanapi.WlanOpenHandle(
        WLAN_API_VERSION, None, ctypes.byref(negotiated_version), ctypes.byref(handle)
    ):
        return False

    interface_list = ctypes.POINTER(_WlanInterfaceInfoList)()
    requested = False
    try:
        if wlanapi.WlanEnumInterfaces(handle, None, ctypes.byref(interface_list)):
            return False
        interface_count = min(interface_list.contents.count, MAX_WLAN_INTERFACES)
        for index in range(interface_count):
            guid = interface_list.contents.items[index].guid
            if wlanapi.WlanScan(handle, ctypes.byref(guid), None, None, None) == 0:
                requested = True
    finally:
        if interface_list:
            wlanapi.WlanFreeMemory(interface_list)
        wlanapi.WlanCloseHandle(handle, None)

    if requested:
        time.sleep(RESCAN_SETTLE_SECONDS)
    return requested


def parse_wifi_interfaces(raw_output: str) -> list[str]:
    """Parse interface names from Windows netsh output."""
    interface_names: list[str] = []
    for line in raw_output.splitlines():
        match = re.match(r"\s*Name\s*:\s*(.+)", line)
        if match:
            interface_name = match.group(1).strip()
            if interface_name and interface_name not in interface_names:
                interface_names.append(interface_name)
    return interface_names

def get_wifi_interfaces() -> list[str]:
    """Return wireless interfaces reported by Windows."""
    result = run_bounded_command(
        ["netsh", "wlan", "show", "interfaces"],
        timeout_seconds=15,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "netsh returned a non-zero exit code.")
    return parse_wifi_interfaces(result.stdout)

def parse_wifi_output(raw_output: str) -> list[NetworkRecord]:
    """Parse raw Windows netsh output into structured network records.
    Args:
        raw_output: The stdout content returned from the netsh Wi-Fi scan command.
    Returns:
        A list of parsed network records with SSID, BSSID, signal strength, and channel.
    """
    networks: list[NetworkRecord] = []
    current_ssid: str | None = None
    current_bssid: str | None = None

    for line in raw_output.split("\n"):
        cleaned = line.strip()
        ssid_match = re.match(r"SSID \d+ : (.+)", cleaned)
        bssid_match = re.match(r"BSSID \d+ *: ([0-9A-Fa-f:-]+)", cleaned)
        signal_match = re.match(r"Signal\s*:\s*(\d+)%", cleaned)
        channel_match = re.match(r"Channel\s*:\s*(\d+)", cleaned)

        if ssid_match:
            current_ssid = ssid_match.group(1).strip() or "Hidden SSID"
        elif bssid_match and current_ssid:
            current_bssid = bssid_match.group(1)
            networks.append(NetworkRecord(ssid=current_ssid, mac_address=current_bssid))
        elif signal_match and current_bssid:
            networks[-1].signal_strength = f"{signal_match.group(1)}%"
        elif channel_match and current_bssid:
            networks[-1].channel = channel_match.group(1)

    return networks

def scan_wifi_networks(interface_name: str | None = None) -> list[NetworkRecord]:
    """Run the Windows Wi-Fi scan and return parsed network records.
    Returns:
        A list containing all discovered wireless networks.
    Raises:
        RuntimeError: If the netsh command returns a non-zero exit code.
    """
    request_wifi_rescan()
    command = ["netsh", "wlan", "show", "networks", "mode=bssid"]
    if interface_name and interface_name != ALL_WIFI_INTERFACES:
        command.append(f"interface={interface_name}")
    result = run_bounded_command(command, timeout_seconds=15)

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "netsh returned a non-zero exit code.")

    return parse_wifi_output(result.stdout)
