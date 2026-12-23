import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check_config_hygiene.py"


def test_hygiene_script_passes():
    proc = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "CONFIG HYGIENE OK" in proc.stdout


def test_filter_safety_allowed_to_contain_interpolation():
    text = (ROOT / "utils" / "filter_safety.py").read_text(encoding="utf-8")
    assert 'user == "' in text
