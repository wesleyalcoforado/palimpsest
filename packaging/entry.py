"""Frozen-app entry point. The __main__ guard matters: spawned neural workers re-import this."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    if "--selftest" in sys.argv:
        from palimpsest import selftest
        sys.exit(selftest.main(sys.argv))
    from palimpsest.ui.app import main
    sys.exit(main())
