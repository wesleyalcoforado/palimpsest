"""Linear algebra (OpenBLAS) on a worker thread needs far more stack than macOS gives a
secondary thread by default (512 KB): the alignment step crashed the whole app with SIGBUS."""
import os
import subprocess
import sys
import textwrap

SCRIPT = textwrap.dedent("""
    import threading, numpy as np
    from PySide6.QtCore import QCoreApplication, QTimer
    from palimpsest.ui import workers
    app = QCoreApplication([])
    out = []
    def solve(progress, cancel):
        a = np.random.rand(3, 3) + 3 * np.eye(3)
        for _ in range(50): np.linalg.inv(a)
        return "pool"
    workers.run_in_background(solve, on_done=out.append, on_error=out.append, pool=workers.SESSION_POOL)
    workers.run_in_background(solve, on_done=out.append, on_error=out.append, pool=workers.IO_POOL)
    def py():
        for _ in range(50): np.linalg.inv(np.eye(3) * 2)
        out.append("thread")
    t = threading.Thread(target=py); t.start(); t.join()
    QTimer.singleShot(2000, app.quit); app.exec()
    print(sorted(map(str, out)))
""")


def test_numerics_do_not_overflow_the_stack_of_worker_threads():
    r = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True, timeout=60,
                       env={"QT_QPA_PLATFORM": "offscreen", "PATH": "",
                            # Windows Python cannot start without SYSTEMROOT (random numbers, DLL lookup)
                            **({"SYSTEMROOT": os.environ["SYSTEMROOT"]} if "SYSTEMROOT" in os.environ else {})})
    assert r.returncode == 0, (r.returncode, r.stderr[-400:])
    assert r.stdout.strip() == "['pool', 'pool', 'thread']"
