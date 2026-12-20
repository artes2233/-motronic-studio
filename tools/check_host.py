"""Run the standalone checks against localhost and synthetic data only."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def run(folder, *args):
    print("+", folder, *args, flush=True)
    env = os.environ.copy()
    env.pop("PYTHONOPTIMIZE", None)
    env.pop("PYTHONPATH", None)
    env["PYTHONUTF8"] = "1"
    subprocess.run(args, cwd=ROOT / folder, env=env, check=True, timeout=90)


def main():
    py = sys.executable
    p01 = "studio/p01_session"
    with tempfile.TemporaryDirectory(prefix="motronic-") as tmp:
        evidence = str(Path(tmp) / "p01")
        run("knowledge/kb44", py, "-B", "test_catalog.py")
        run(p01, py, "-I", "-B", "tests/test_cpu.py")
        run(p01, py, "-I", "-B", "tests/test_http.py", evidence)
        run(p01, py, "-I", "-B", "tests/verify_results.py", evidence)
        run("studio/b25_contract_fixture", py, "-B", "qa_http_contract.py",
            "--out", str(Path(tmp) / "fixture"))
        run("studio/m50b25_reference", "node", "assess.test.mjs")
    print("PASS: offline checks only. No native ECU or GUI exercised.")


if __name__ == "__main__":
    main()
