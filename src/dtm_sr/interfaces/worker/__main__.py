"""Module execution entrypoint for the worker container."""

from dtm_sr.interfaces.worker.runner import main

if __name__ == "__main__":
    raise SystemExit(main())
