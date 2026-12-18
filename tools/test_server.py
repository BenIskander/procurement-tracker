"""Run an unmodified application entry point until the test parent closes stdin."""
import _thread
import runpy
import sys
import threading
from pathlib import Path


def interrupt_on_eof():
    sys.stdin.buffer.read(1)
    _thread.interrupt_main()


if __name__ == "__main__":
    script = Path(sys.argv[1]).resolve()
    sys.argv = [str(script), *sys.argv[2:]]
    sys.path.insert(0, str(script.parent))
    entry = runpy.run_path(str(script))
    # The pipe also reaches the interpreter behind a Windows venv launcher.
    threading.Thread(target=interrupt_on_eof, daemon=True).start()
    entry["main"]()
