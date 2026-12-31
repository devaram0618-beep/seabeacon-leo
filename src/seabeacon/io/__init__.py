"""Serial I/O package for SeaBeacon-LEO."""
from seabeacon.io.serial_hub import SerialHub, detect_ports, open_hub, parse_serial_line

__all__ = ["SerialHub", "detect_ports", "open_hub", "parse_serial_line"]
