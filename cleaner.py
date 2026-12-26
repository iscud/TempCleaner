from __future__ import annotations

import csv
import ctypes
import os
import stat
import subprocess
import sys
import time
from ctypes import wintypes
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from threading import Event

import safedelete

DAY = 86400

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
]
_kernel32.CreateFileW.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

_DELETE = 0x00010000
_OPEN_EXISTING = 3
_BACKUP_SEMANTICS = 0x02000000
_OPEN_REPARSE_POINT = 0x00200000
_INVALID_HANDLE = wintypes.HANDLE(-1).value
_ERROR_SHARING_VIOLATION = 32
_ERROR_LOCK_VIOLATION = 33


class State(Enum):
    SAFE = "safe"
    RECENT = "recent"
    IN_USE = "in_use"
    PROTECTED = "protected"
    DENIED = "denied"
    MISSING = "missing"


@dataclass
class Unit:
    path: str
    size: int = 0
    newest: float = 0.0
    state: State = State.SAFE
    files: list[tuple[str, int]] = field(default_factory=list)
    dirs: list[str] = field(default_factory=list)


@dataclass
class Category:
    key: str
    name: str
    roots: list[str]
    whole: bool = False
    use_age: bool = True
    processes: tuple[str, ...] = ()


@dataclass
class ScanResult:
    category: Category
    units: list[Unit] = field(default_factory=list)
    blocked_by: str = ""
    denied: bool = False

    @property
    def safe(self) -> list[Unit]:
        return [u for u in self.units if u.state is State.SAFE]


@dataclass
class CleanResult:
    state: State
    freed: int = 0
    deleted: int = 0
    failed: int = 0


class Cancelled(Exception):
    pass


def is_admin() -> bool:
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def format_size(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def _long(path: str) -> str:
    path = os.path.abspath(path)
    if path.startswith("\\\\"):
        return path
    return "\\\\?\\" + path


def _norm(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


def _contains(parent: str, child: str) -> bool:
    try:
        return os.path.commonpath([parent, child]) == parent
    except ValueError:
        return False


def is_valid_temp_root(path: str) -> bool:
    if not path or not os.path.isdir(path):
        return False
    root = _norm(path)
    name = os.path.basename(root)
    if "temp" not in name and "tmp" not in name:
        return False
    important = [str(Path.home()), safedelete.windows_dir()]
    return not any(_contains(root, _norm(p)) for p in important)


def _is_link(info: os.stat_result) -> bool:
    return bool(info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _timestamp(info: os.stat_result) -> float:
    return max(info.st_mtime, getattr(info, "st_birthtime", info.st_ctime))


def _open_error(path: str) -> int:
    handle = _kernel32.CreateFileW(
        path, _DELETE, 0, None, _OPEN_EXISTING,
        _BACKUP_SEMANTICS | _OPEN_REPARSE_POINT, None,
    )
    if handle == _INVALID_HANDLE:
        return ctypes.get_last_error()
    _kernel32.CloseHandle(handle)
    return 0


def running_processes() -> set[str] | None:
    try:
        tasklist = os.path.join(safedelete.windows_dir(), "System32", "tasklist.exe")
        out = subprocess.run(
            [tasklist, "/fo", "csv", "/nh"], capture_output=True, text=True,
            errors="replace", timeout=30, check=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return {row[0].lower() for row in csv.reader(out.splitlines()) if row}


def blocking_process(category: Category) -> str:
    if not category.processes:
        return ""
    running = running_processes()
    if running is None:
        return category.processes[0]
    return next((p for p in category.processes if p in running), "")


def _own_paths() -> list[str]:
    paths = [os.path.abspath(__file__), sys.executable, os.getcwd()]
    if bundle := getattr(sys, "_MEIPASS", None):
        paths.append(bundle)
    return [_norm(p) for p in paths]


def _chromium_caches(user_data: Path) -> list[str]:
    found = []
    for profile in [user_data / "Default", *user_data.glob("Profile *")]:
        for name in ("Cache", "Code Cache", "GPUCache"):
            if (profile / name).is_dir():
                found.append(str(profile / name))
    return found


def is_allowed_root(path: str) -> bool:
    if not os.path.isdir(path) or not safedelete.is_direct(path):
        return False
    if not is_admin():
        return True
    real = os.path.normcase(path)
    windows_temp = os.path.join(safedelete.windows_dir(), "Temp")
    return (real == os.path.normcase(windows_temp)
            or _contains(os.path.normcase(safedelete.profile_dir()), real))


def build_categories() -> list[Category]:
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    windows = Path(safedelete.windows_dir())

    user_temp: list[str] = []
    seen = {_norm(str(windows / "Temp"))}
    for path in (os.environ.get("TEMP"), os.environ.get("TMP"), str(local / "Temp")):
        if path and is_valid_temp_root(path) and _norm(path) not in seen:
            seen.add(_norm(path))
            user_temp.append(path)

    wer = local / "Microsoft/Windows/WER"
    firefox = local / "Mozilla/Firefox/Profiles"
    categories = [
        Category("user_temp", "User temporary files", user_temp),
        Category("win_temp", "Windows temporary files", [str(windows / "Temp")]),
        Category("crash", "Crash reports", [
            str(local / "CrashDumps"),
            str(wer / "ReportArchive"),
            str(wer / "ReportQueue"),
        ]),
        Category("shader", "DirectX cache", [str(local / "D3DSCache")]),
    ]
    browsers = [
        ("chrome", "Google Chrome cache", "chrome.exe",
         _chromium_caches(local / "Google/Chrome/User Data")),
        ("edge", "Microsoft Edge cache", "msedge.exe",
         _chromium_caches(local / "Microsoft/Edge/User Data")),
        ("brave", "Brave cache", "brave.exe",
         _chromium_caches(local / "BraveSoftware/Brave-Browser/User Data")),
        ("firefox", "Firefox cache", "firefox.exe",
         [str(p) for p in firefox.glob("*/cache2")]),
    ]
    for key, name, process, roots in browsers:
        categories.append(Category(key, name, roots, whole=True, use_age=False,
                                   processes=(process,)))
    for category in categories:
        roots = [safedelete.full_name(r) for r in category.roots]
        category.roots = [r for r in roots if is_allowed_root(r)]
    return [c for c in categories if c.roots]


def inspect(path: str, min_age: float, cancel: Event | None = None) -> Unit:
    unit = Unit(path)
    real = _norm(path)
    if any(_contains(real, own) for own in _own_paths()):
        unit.state = State.PROTECTED
        return unit

    root = _long(path)
    try:
        info = os.lstat(root)
        unit.newest = _timestamp(info)
        if _is_link(info):
            unit.state = State.PROTECTED
            return unit
        if stat.S_ISDIR(info.st_mode):
            unit.dirs.append(root)
        else:
            unit.files.append((root, info.st_size))
            unit.size = info.st_size

        pending = list(unit.dirs)
        while pending:
            with os.scandir(pending.pop()) as entries:
                for entry in entries:
                    if cancel and cancel.is_set():
                        raise Cancelled
                    info = entry.stat(follow_symlinks=False)
                    if _is_link(info):
                        unit.state = State.PROTECTED
                        continue
                    unit.newest = max(unit.newest, _timestamp(info))
                    if stat.S_ISDIR(info.st_mode):
                        unit.dirs.append(entry.path)
                        pending.append(entry.path)
                    else:
                        unit.files.append((entry.path, info.st_size))
                        unit.size += info.st_size
    except FileNotFoundError:
        unit.state = State.MISSING
        return unit
    except OSError:
        unit.state = State.DENIED
        return unit

    if unit.state is not State.SAFE:
        return unit
    if min_age and time.time() - unit.newest < min_age:
        unit.state = State.RECENT
        return unit

    for item in [*(f for f, _ in unit.files), *unit.dirs]:
        if cancel and cancel.is_set():
            raise Cancelled
        error = _open_error(item)
        if error in (_ERROR_SHARING_VIOLATION, _ERROR_LOCK_VIOLATION):
            unit.state = State.IN_USE
            return unit
        if error:
            unit.state = State.DENIED
            return unit
    return unit


def scan(category: Category, min_age: float, cancel: Event | None = None) -> ScanResult:
    result = ScanResult(category)
    result.blocked_by = blocking_process(category)
    if result.blocked_by:
        return result

    age = min_age if category.use_age else 0
    paths: list[str] = []
    for root in category.roots:
        if category.whole:
            paths.append(root)
            continue
        try:
            paths.extend(os.path.join(root, name) for name in os.listdir(root))
        except OSError:
            result.denied = True
    for path in paths:
        if cancel and cancel.is_set():
            raise Cancelled
        unit = inspect(path, age, cancel)
        if unit.state is not State.MISSING:
            result.units.append(unit)
    result.units.sort(key=lambda u: (u.state is not State.SAFE, -u.size))
    return result


def clean_unit(category: Category, path: str, min_age: float) -> CleanResult:
    unit = inspect(path, min_age if category.use_age else 0)
    result = CleanResult(unit.state)
    if unit.state is not State.SAFE:
        return result

    for file, size in unit.files:
        try:
            safedelete.delete(file)
        except FileNotFoundError:
            continue
        except OSError:
            result.failed += 1
        else:
            result.deleted += 1
            result.freed += size
    for folder in reversed(unit.dirs):
        try:
            safedelete.delete(folder)
        except FileNotFoundError:
            continue
        except OSError:
            result.failed += 1
    return result
