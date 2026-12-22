"""Compatibility entry point for experiments.sweep."""
import sys

if __name__ == "__main__":
    from runpy import run_module
    run_module("experiments.sweep", run_name="__main__", alter_sys=True)
else:
    from experiments import sweep as _impl
    sys.modules[__name__] = _impl
