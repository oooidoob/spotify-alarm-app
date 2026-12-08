"""Windows Task Scheduler synchronization for Spotify alarms."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from storage import ALL_DAYS, Alarm

TASK_PREFIX = "SpotifyAlarmApp_"


def task_name_for(alarm_id: str) -> str:
    return f"{TASK_PREFIX}{alarm_id}"


def build_trigger_command(alarm_id: str, app_script: Path | None = None) -> tuple[str, str]:
    """Return `(executable, arguments)` for running `--trigger <alarm_id>` silently."""
    if getattr(sys, "frozen", False):
        return sys.executable, f'--trigger "{alarm_id}"'

    script = app_script or (Path(__file__).resolve().parent / "app.py")
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    runner = str(pythonw if pythonw.exists() else exe)
    return runner, f'"{script}" --trigger "{alarm_id}"'


def build_schtasks_create_args(alarm: Alarm, app_script: Path | None = None) -> list[str]:
    """Build `schtasks.exe /Create` argument list for an alarm."""
    exe, args = build_trigger_command(alarm.id, app_script=app_script)
    task_run = f'"{exe}" {args}'
    day_set = set(alarm.days)

    cmd = [
        "schtasks.exe",
        "/Create",
        "/F",
        "/TN",
        task_name_for(alarm.id),
        "/TR",
        task_run,
        "/ST",
        alarm.time,
    ]
    if not day_set or day_set == set(ALL_DAYS):
        cmd.extend(["/SC", "DAILY"])
    else:
        ordered = [d for d in ALL_DAYS if d in day_set]
        cmd.extend(["/SC", "WEEKLY", "/D", ",".join(ordered)])
    return cmd


def sync_alarm_task(alarm: Alarm, app_script: Path | None = None) -> None:
    """Register/update the Windows Scheduled Task if enabled, or remove it if disabled."""
    if os.name != "nt":
        return
    if not alarm.enabled:
        delete_alarm_task(alarm.id)
        return

    cmd = build_schtasks_create_args(alarm, app_script=app_script)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise RuntimeError(f"Failed to register Windows task '{task_name_for(alarm.id)}': {detail}")


def delete_alarm_task(alarm_id: str) -> None:
    """Delete the Windows Scheduled Task for `alarm_id` if it exists."""
    if os.name != "nt":
        return
    subprocess.run(
        ["schtasks.exe", "/Delete", "/TN", task_name_for(alarm_id), "/F"],
        capture_output=True,
        text=True,
        check=False,
    )
