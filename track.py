"""Compatibility entry point for orbit.control.track."""
import sys

from orbit.control import track as _impl
sys.modules[__name__] = _impl
