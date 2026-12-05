from types import SimpleNamespace

from connector.local import system_info


def test_system_info_uses_real_collectors_without_exposing_paths(monkeypatch):
    monkeypatch.setattr(system_info, "version", lambda _: "2.9.0")
    monkeypatch.setattr(system_info.psutil, "cpu_percent", lambda **_: 12.5)
    monkeypatch.setattr(system_info.psutil, "cpu_count", lambda: 4)
    monkeypatch.setattr(
        system_info.psutil,
        "virtual_memory",
        lambda: SimpleNamespace(total=8000, available=6000, percent=25),
    )
    monkeypatch.setattr(
        system_info.psutil,
        "disk_usage",
        lambda _: SimpleNamespace(total=10000, used=3000, free=7000, percent=30),
    )
    data = system_info.collect()
    assert data["connectorVersion"] == "2.9.0"
    assert data["cpuPercent"] == 12.5 and data["cpuCount"] == 4
    assert data["memory"] == {"total": 8000, "used": 2000, "percent": 25}
    assert data["disk"]["free"] == 7000
    assert "path" not in data and "env" not in data


def test_collector_errors_remain_unknown(monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("private host diagnostic")

    monkeypatch.setattr(system_info.psutil, "cpu_percent", fail)
    monkeypatch.setattr(system_info.psutil, "virtual_memory", fail)
    monkeypatch.setattr(system_info.psutil, "disk_usage", fail)
    result = system_info.collect()
    assert (
        result["cpuPercent"] is None
        and result["memory"] is None
        and result["disk"] is None
    )
    assert "private" not in str(result)
