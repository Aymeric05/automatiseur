import traceback

from .cli import main

CRASH_EXIT_CODE = 3  # start_monitor.cmd restarts the app on it; 1 (Python's own crash code) stops it for good


def run() -> int:
    try:
        return main()
    except Exception:  # e.g. a MemoryError while the PC is short of memory
        traceback.print_exc()
        return CRASH_EXIT_CODE


if __name__ == "__main__":
    raise SystemExit(run())
