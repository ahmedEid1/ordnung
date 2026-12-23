"""CI's check on Windows and macOS: the wheel installs and runs there, and the tests of what differs per system pass."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: The tests whose subject differs per system: locks across processes, durable writes, network lookups, autostart and
#: app-menu entries, SQLite, Tesseract missing, npm's claude.cmd.
TESTS = (
    "tests/test_platform_smoke.py",
    "tests/test_cli.py::test_the_lock_keeps_a_second_writer_out",
    "tests/test_cli.py::test_the_lock_waits_up_to_its_timeout",
    "tests/test_cli.py::test_a_lock_held_by_another_process_blocks_until_it_exits",
    *sorted(path.relative_to(ROOT).as_posix() for path in (ROOT / "tests").glob("test_sync_*.py")),
    "tests/test_phone_net.py",
    "tests/test_phone_tls.py",
    "tests/test_phone_listener.py",
    "tests/test_autostart.py",
    "tests/test_shortcut.py",
    "tests/test_backup.py",
    "tests/test_backup_container.py",
    "tests/test_rules_postcodes.py",
    "tests/test_make_postcode_table.py",
    "tests/test_encryption.py",
    "tests/test_store_ledger_token.py",
    "tests/test_ocr.py",
    "tests/test_doctor_pictures.py",
    "tests/test_claude_cli_windows.py",
)

#: What the installed wheel's own Python checks: the postcode table ships and reads as UTF-8, and nothing fails in the
#: doctor but Claude's checks (it isn't set up here), which is what the command's exit code said; without Tesseract,
#: text in pictures is "optional".
_INSTALLED = """
import sys
from pathlib import Path
from ordnung.doctor import run_doctor_sync
from ordnung.rules.postcodes import land_of_postcode

assert land_of_postcode("80331") == "BY"
checks = {check.id: check for check in run_doctor_sync(Path(sys.argv[1])).checks}
failed = [name for name, check in checks.items() if check.status == "fail"]
assert all(name.startswith("claude") for name in failed), failed
assert int(sys.argv[2]) == (1 if failed else 0), (sys.argv[2], failed)
assert (checks["ocr"].status, checks["ocr"].detail) == ("info", "Not installed (optional)"), checks["ocr"]
if sys.platform == "win32":  # Ordnung can't check BitLocker
    assert checks["disk_encryption"].status == "info", checks["disk_encryption"]
"""


def _run(*command: str | Path, cwd: Path = ROOT, check: bool = True) -> int:
    print("+", *command, flush=True)
    return subprocess.run([str(part) for part in command], cwd=cwd, check=check).returncode


def check_wheel(folder: Path) -> None:
    """Build the wheel, install it into a clean venv in ``folder`` and run it there, outside the checkout."""
    _run(
        "uv",
        "build",
        "--wheel",
        "--out-dir",
        folder,
        "--build-constraints",
        "build-constraints.txt",
        "--require-hashes",
    )
    (wheel,) = folder.glob("ordnung-*.whl")
    _run("uv", "venv", folder / "venv")
    windows = sys.platform == "win32"
    programs = folder / "venv" / ("Scripts" if windows else "bin")
    python, ordnung = (programs / f"{name}{'.exe' if windows else ''}" for name in ("python", "ordnung"))
    _run("uv", "pip", "install", "--python", python, wheel, "-c", "constraints.txt")
    reported = subprocess.run(
        [str(ordnung), "--version"], cwd=folder, check=True, capture_output=True, text=True
    ).stdout.strip()
    assert reported == f"ordnung {wheel.name.split('-')[1]}", (reported, wheel.name)
    _run(ordnung, "demo", "--check", cwd=folder)
    data = folder / "data"
    code = _run(ordnung, "--data-dir", data, "doctor", cwd=folder, check=False)
    _run(python, "-c", _INSTALLED, data, str(code), cwd=folder)


def main() -> None:
    os.environ["PYTHONIOENCODING"] = "utf-8"  # a Windows pipe would use the ANSI code page
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        check_wheel(Path(folder).resolve())
    _run(sys.executable, "-m", "pytest", "-m", "not slow", "--durations=20", *TESTS)


if __name__ == "__main__":
    main()
