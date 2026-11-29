"""Route a request to one specialist and one skill."""

from __future__ import annotations

from pathlib import Path
import re

from gpview_agent.tools.structure import classify

SPECIALISTS = {
    "structure": {
        "title": "Structure agent",
        "purpose": "Read coordinates and open a browser page with 2D and 3D molecule views.",
        "skills": ["gaussian-job", "display-structure", "molecule-view", "molecule-examples", "geometry-measurement"],
    },
    "animation": {
        "title": "Animation agent",
        "purpose": "Read xyz trajectories and bond-length series.",
        "skills": ["animate-xyz"],
    },
    "cube": {
        "title": "Cube agent",
        "purpose": "Inspect, transform, combine, and draw scalar Gaussian cubes.",
        "skills": ["cube-single", "cube-pair", "cube-arithmetic", "cube-rdg", "cube-preview"],
    },
    "spectra": {
        "title": "Spectra agent",
        "purpose": "Broaden orbital energies or oscillator strengths the way GPView plots DOS and spectra.",
        "skills": ["dos-spectrum"],
    },
    "wavefunction": {
        "title": "Wavefunction agent",
        "purpose": "Read fchk, wfx, and text rwf dumps. Do not invent orbital grids.",
        "skills": ["rwf-extract", "fchk-wavefunction", "wfx-grids"],
    },
    "density": {
        "title": "Density-matrix agent",
        "purpose": "Mayer bond orders and atom-blocked charge-transfer numbers.",
        "skills": ["transition-density", "contour-matrix"],
    },
}


def excluded_dynamics(message: str) -> bool:
    """NAMD and NA-ESMD are not part of this program."""
    text = " ".join(message.lower().replace("_", " ").split())
    folded = text.replace("-", " ")
    return "na esmd" in folded or "naesmd" in text or " namd" in f" {folded} "


def wants_examples(message: str) -> bool:
    """True when the person wants a sample molecule and did not give a file."""
    text = " ".join(message.lower().split())
    if any(word in text for word in ("orbital", "cube", "density", "isosurface")):
        return False
    words = set(text.replace("-", " ").split())
    if words & {"gaussian", "dft", "opt", "gjf", "input", "basis", "functional", "fchk", "wfx", "rwf", "dos"}:
        return False
    phrases = (
        "some examples",
        "show examples",
        "see examples",
        "load examples",
        "example molecules",
        "example molecule",
        "example structures",
        "example structure",
        "give examples",
        "list examples",
        "where is the link",
        "where's the link",
        "wheres the link",
    )
    if any(phrase in text for phrase in phrases):
        return True
    if text.startswith(("how ", "why ", "explain", "what ", "what's", "whats", "describe")):
        return False
    seeing = any(word in text for word in ("view", "show", "see", "visualize", "visualise", "look at"))
    molecule = any(word in text for word in ("molecule", "molecules", "3d", "2d", "ball-and-stick", "ball and stick"))
    return seeing and molecule


def route(message: str, paths: list[str]) -> tuple[str, str]:
    text = message.lower()
    if wants_examples(text) and not paths:
        return "structure", "molecule-examples"
    kinds = []
    for raw in paths:
        path = Path(raw)
        kinds.append(classify(path) if path.exists() else path.suffix.lower())
    if paths and re.search(r'\b(distance|bond length|angle|dihedral|measure|measurement|measurements)\b', text):
        return 'structure', 'geometry-measurement'
    if any(kind == 'gaussian-fchk' for kind in kinds) and any(word in text for word in ('cube', 'grid')):
        return 'wavefunction', 'wfx-grids'
    structure = any(kind in {"xyz", "gaussian-input", "gaussian-log", "pdb", "gaussian-fchk"} for kind in kinds)
    if structure and any(word in text for word in ("visualiz", "2d", "3d", "molecule", "ball-and-stick", "ball and stick")) and not any(
        word in text for word in ("orbital", "cube", "density", "isosurface")
    ):
        return "structure", "molecule-view"
    if any(kind == "xyz" for kind in kinds) and any(
        word in text for word in ("trajectory", "animate", "animation", "bond", "frame")
    ):
        return "animation", "animate-xyz"
    if any(kind in ("gaussian-fchk",) for kind in kinds) or "fchk" in text or "natural transition" in text or "natural orbital" in text:
        return "wavefunction", "fchk-wavefunction"
    if any(kind == "gaussian-wfx" for kind in kinds) or text.endswith(".wfx") or " wfx" in f" {text}":
        return "wavefunction", "wfx-grids"
    if any(kind == "gaussian-rwf-dump" for kind in kinds) or "rwf" in text:
        return "wavefunction", "rwf-extract"
    if any(word in text for word in ("mayer", "bond order", "charge transfer", "transition density", "wiberg")):
        return "density", "transition-density" if "charge" in text or "transition" in text else "contour-matrix"
    if any(word in text for word in ("dos", "spectrum", "oscillator", "lorentzian", "broaden")):
        return "spectra", "dos-spectrum"
    if any(kind == "cube" for kind in kinds) or "cube" in text:
        if any(word in text for word in ("visualiz", "preview", "slice", "heatmap", "see the cube", "show the cube")):
            return "cube", "cube-preview"
        if "rdg" in text or "reduced density" in text:
            return "cube", "cube-rdg"
        if any(word in text for word in ("square", "scale", "add", "subtract", "bohr", "angstrom", "difference")):
            return "cube", "cube-arithmetic"
        if "pair" in text or "homo" in text or "both cubes" in text:
            return "cube", "cube-pair"
        return "cube", "cube-single"
    from gpview_agent.tools.gaussian import wants_gaussian_job

    if wants_gaussian_job(text) and "cube" not in text:
        return "structure", "gaussian-job"
    return "structure", "display-structure"
