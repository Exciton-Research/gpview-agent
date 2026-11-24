"""Compatibility imports for :mod:`gpview.rwf`.

Calculations live in gpview so the CLI and agent always use the same backend.
"""
from gpview import rwf as _backend
from gpview.rwf import *  # noqa: F401,F403


def __getattr__(name):
    return getattr(_backend, name)
