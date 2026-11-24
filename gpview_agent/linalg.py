"""Compatibility imports for :mod:`gpview.linalg`.

Calculations live in gpview so the CLI and agent always use the same backend.
"""
from gpview import linalg as _backend
from gpview.linalg import *  # noqa: F401,F403


def __getattr__(name):
    return getattr(_backend, name)
