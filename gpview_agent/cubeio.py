"""Compatibility imports for the shared GPView cube data API."""
from gpview import cubeio as _backend
from gpview.cubeio import *  # noqa: F401,F403


def __getattr__(name):
    return getattr(_backend, name)
