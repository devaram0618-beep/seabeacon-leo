"""Allow `python -m seabeacon` execution."""
from seabeacon.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
