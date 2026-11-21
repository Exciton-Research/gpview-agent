"""Decide what the person wants before any tool runs."""

from __future__ import annotations

from gpview_agent.router import excluded_dynamics, route, wants_examples
from gpview_agent.tools.gaussian import explains_gaussian, wants_gaussian_job


def classify_intent(message: str, paths: list[str], failed: bool = False) -> str:
    """Return answer, plan, act, or fix."""
    if excluded_dynamics(message):
        return "answer"
    text = message.lower().strip()
    if failed or any(word in text for word in ("fix", "failed", "error", "retry", "wrong")):
        return "fix"
    if any(
        phrase in text
        for phrase in (
            "not in the file",
            "not in that file",
            "no such file",
            "no file",
            "didn't create",
            "did not create",
            "not created",
            "you didn't",
            "you did not",
            "where is the file",
        )
    ):
        return "fix"
    if text.startswith(("plan ", "plan the", "what should", "which steps", "workflow")) or " plan " in f" {text} ":
        return "plan"
    if explains_gaussian(text):
        return "answer"
    if wants_gaussian_job(text):
        return "act"
    if wants_examples(text):
        return "act"
    asks = text.startswith(("how", "what", "why", "explain", "tell me", "describe", "what's", "whats"))
    acts = any(
        word in text
        for word in (
            "compute",
            "calculate",
            "build",
            "write",
            "create",
            "save",
            "generate",
            "run",
            "make",
            "square",
            "convert",
            "extract",
            "plot",
            "visualize",
            "slice",
        )
    )
    if asks and not acts:
        return "answer"
    if paths or acts:
        return "act"
    return "answer"


def choose_agent(message: str, paths: list[str], chosen: str | None = None) -> str:
    if chosen:
        return chosen
    text = message.lower()
    if wants_examples(text):
        return "structure"
    if any(word in text for word in ("visualiz", "2d", "3d", "molecule", "ball-and-stick", "ball and stick")) and not any(
        word in text for word in ("orbital", "cube", "density", "isosurface")
    ):
        return "structure"
    if any(word in text for word in ("wave", "orbital", "fchk", "wfx", "rwf", "natural")):
        return "wavefunction"
    specialist, _skill = route(message, paths)
    return specialist
