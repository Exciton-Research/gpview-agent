"""Compatibility imports for :mod:`gpview.angular`.

Calculations live in gpview so the CLI and agent always use the same backend.
"""
from gpview import angular as _backend
from gpview.angular import *  # noqa: F401,F403


def __getattr__(name):
    return getattr(_backend, name)
