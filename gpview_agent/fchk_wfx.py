"""Compatibility imports for :mod:`gpview.fchk_wfx`.

Calculations live in gpview so the CLI and agent always use the same backend.
"""
from gpview import fchk_wfx as _backend
from gpview.fchk_wfx import *  # noqa: F401,F403


def __getattr__(name):
    return getattr(_backend, name)
