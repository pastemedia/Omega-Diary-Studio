import os, sys, traceback, ctypes
from pathlib import Path


def problem(*args):
    log = Path(os.environ["LOCALAPPDATA"]) / "Omega-Design-Studio-error.txt"
    log.write_text("".join(traceback.format_exception(*args)), encoding="utf8")
    ctypes.windll.user32.MessageBoxW(
        None,
        "An error occurred. Details saved to " + str(log),
        "Omega Design Studio",
        16,
    )


if __name__ == "__main__":
    sys.excepthook = problem
    from main import run

    sys.exit(run())
