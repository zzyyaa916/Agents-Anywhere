"""Read host telemetry only; never execute remote commands or expose paths."""

import platform
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import psutil


def collect():
    try:
        installed = version("anywhere-cli")
    except PackageNotFoundError:
        installed = None
    result = {
        "sampledAt": datetime.now(UTC).isoformat(),
        "connectorVersion": installed,
        "hostname": platform.node(),
        "os": platform.system(),
        "architecture": platform.machine(),
        "cpuCount": psutil.cpu_count(),
        "cpuPercent": None,
        "memory": None,
        "disk": None,
    }
    try:
        result["cpuPercent"] = psutil.cpu_percent(interval=0.1)
    except (OSError, psutil.Error):
        pass
    try:
        memory = psutil.virtual_memory()
        result["memory"] = {
            "total": memory.total,
            "used": memory.total - memory.available,
            "percent": memory.percent,
        }
    except (OSError, psutil.Error):
        pass
    try:
        disk = psutil.disk_usage(Path.home().anchor)
        result["disk"] = {
            "total": disk.total,
            "used": disk.used,
            "free": disk.free,
            "percent": disk.percent,
        }
    except (OSError, psutil.Error):
        pass
    return result
