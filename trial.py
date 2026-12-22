"""Compatibility entry point for benchmarks.trial."""
import sys

if __name__ == "__main__":
    from runpy import run_module
    run_module("benchmarks.trial", run_name="__main__", alter_sys=True)
else:
    from benchmarks import trial as _impl
    sys.modules[__name__] = _impl
