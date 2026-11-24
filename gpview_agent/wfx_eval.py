"""Compatibility imports for :mod:`gpview.wfx_eval`.

Calculations live in gpview so the CLI and agent always use the same backend.
"""
from gpview import wfx_eval as _backend
from gpview.wfx_eval import *  # noqa: F401,F403


def __getattr__(name):
    return getattr(_backend, name)
