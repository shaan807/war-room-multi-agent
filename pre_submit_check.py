import shutil
import subprocess
import sys
from pathlib import Path


def _run_step(label: str, cmd: list[str]) -> None:
    print(f"\n[STEP] {label}")
    print("[CMD]", " ".join(cmd))
    result = subprocess.run(cmd, check=False)
    if result.returncode != 0:
        raise SystemExit(f"Step failed: {label}")


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    python_exe = sys.executable

    _run_step(
        "Run assessment compliance checks",
        [python_exe, str(base_dir / "compliance_check.py")],
    )

    _run_step(
        "Run built-in quality checks",
        [python_exe, str(base_dir / "quality_check.py")],
    )

    if shutil.which("pytest") or (base_dir.parent / ".venv" / "Scripts" / "pytest.exe").exists():
        _run_step(
            "Run pytest regression suite",
            [python_exe, "-m", "pytest", str(base_dir / "tests"), "-q"],
        )
    else:
        print("\n[INFO] pytest not detected in PATH. Skipping pytest step.")

    _run_step(
        "Generate demo artifacts for all scenarios",
        [python_exe, str(base_dir / "run_demo.py")],
    )

    print("\nAll pre-submit checks completed successfully.")
    print("Artifacts are available in outputs/ and traces/.")


if __name__ == "__main__":
    main()
