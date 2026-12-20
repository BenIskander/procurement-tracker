"""Regression for the historical Windows venv launcher/project-lock cleanup race."""
from pathlib import Path
import os
import queue
import subprocess
import sys
import tempfile
import threading
import unittest
import venv

ROOT = Path(__file__).resolve().parents[1]


class ServerProcessRegression(unittest.TestCase):
    def test_candidate_smoke_imports_tools_with_isolated_python(self):
        # Embedded Python's ._pth omits the script directory just as -I does.
        script = ROOT / "tools/ci_artifact_smoke.py"
        command = "import runpy,sys; runpy.run_path(sys.argv[1],run_name='audit'); import package_analysis"
        result = subprocess.run([sys.executable, "-I", "-c", command, str(script)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_venv_eof_releases_owned_lock_before_wait_returns(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            venv.create(root / "venv", with_pip=False)
            python = root / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            fixture = root / "fixture.py"
            fixture.write_text('''import os, time
from pathlib import Path
def main():
    path = Path(__file__).with_name(".writer.lock")
    stream = path.open("w+b")
    stream.write(b"0")
    stream.flush()
    stream.seek(0)
    if os.name == "nt":
        import msvcrt
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
    print("lock-held", flush=True)
    try:
        while True:
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        stream.close()
        print("lock-released", flush=True)
''', encoding="utf-8")
            for _ in range(3):
                process = subprocess.Popen([str(python), str(ROOT / "tools/test_server.py"), str(fixture)],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                lines = queue.Queue()
                reader = threading.Thread(target=lambda: lines.put(process.stdout.readline()), daemon=True)
                reader.start()
                try:
                    self.assertEqual(lines.get(timeout=10).strip(), "lock-held")
                    process.stdin.close()
                    self.assertEqual(process.wait(timeout=10), 0)
                    self.assertEqual(process.stdout.read().strip(), "lock-released")
                    # No retry: the redirected worker must have closed its file.
                    (root / ".writer.lock").unlink()
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=10)
                    if not process.stdin.closed:
                        process.stdin.close()
                    process.stdout.close()
                    process.stderr.close()
                    reader.join(timeout=1)


if __name__ == "__main__":
    unittest.main()
