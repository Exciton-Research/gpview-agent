"""Route a request to one specialist and one skill."""

from __future__ import annotations

from pathlib import Path

from gpview_agent.tools.structure import classify

SPECIALISTS = {
    "structure": {
        "title": "Structure agent",
        "purpose": "Read molecular coordinates from the file types GPView displays.",
        "skills": ["display-structure"],
    },
    "animation": {
        "title": "Animation agent",
        "purpose": "Read xyz trajectories and one NA-ESMD result directory.",
        "skills": ["animate-xyz", "animate-naesmd"],
    },
    "cube": {
        "title": "Cube agent",
        "purpose": "Inspect, transform, and combine scalar Gaussian cubes.",
        "skills": ["cube-single", "cube-pair", "cube-arithmetic", "cube-rdg"],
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


def route(message: str, paths: list[str]) -> tuple[str, str]:
    text = message.lower()
    kinds = []
    for raw in paths:
        path = Path(raw)
        kinds.append(classify(path) if path.exists() else path.suffix.lower())
    if any(kind == "naesmd-directory" for kind in kinds) or any(word in text for word in ("na-esmd", "naesmd", "hopping", "nonadiabatic", "non-adiabatic")):
        return "animation", "animate-naesmd"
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
        if "rdg" in text or "reduced density" in text:
            return "cube", "cube-rdg"
        if any(word in text for word in ("square", "scale", "add", "subtract", "bohr", "angstrom", "difference")):
            return "cube", "cube-arithmetic"
        if "pair" in text or "homo" in text or "both cubes" in text:
            return "cube", "cube-pair"
        return "cube", "cube-single"
    return "structure", "display-structure"
