"""Write a Gaussian input under experiments/ and the run log under logs/."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from gpview_agent.registry import ToolError, ok, registry

_ALIASES = (
    ("h2o", "water"),
    ("water", "water"),
    ("nh3", "ammonia"),
    ("ammonia", "ammonia"),
    ("ch4", "methane"),
    ("methane", "methane"),
    ("formaldehyde", "formaldehyde"),
    ("benzene", "benzene"),
)
_EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def wants_gaussian_job(message: str) -> bool:
    text = " ".join(message.lower().replace("-", " ").split())
    if not any(word in text for word in ("gaussian", "gausian", "g16", "g09", "gjf")):
        return False
    words = set(text.split())
    return bool(words & {"create", "write", "run", "make", "save", "generate", "build"})


def job_arguments(message: str) -> dict | None:
    """Arguments for a built-in molecule. None when the geometry is not one of those."""
    text = " ".join(message.lower().replace("-", " ").split())
    words = set(text.split())
    molecule = next((name for alias, name in _ALIASES if alias in words or alias in text), None)
    if molecule is None:
        return None
    if "h2o" in words or "h2o" in text:
        stem = "h2o"
    else:
        stem = molecule
    if "opt" in words and not stem.endswith("_opt"):
        stem += "_opt"
    route = _route(words)
    title = f"{molecule} geometry optimization" if "Opt" in route else molecule
    return {"name": stem, "molecule": molecule, "route": route, "title": title}


def _route(words: set[str]) -> str:
    method = "HF/6-31G(d)" if "hf" in words or "hartree" in words else "B3LYP/6-31G(d)"
    if "sp" in words or "energy" in words:
        task = "SP"
    else:
        parts = []
        if "opt" in words or "optimization" in words or "optimise" in words or "optimize" in words:
            parts.append("Opt")
        if "freq" in words or "frequency" in words or "frequencies" in words:
            parts.append("Freq")
        task = " ".join(parts) or "Opt"
    return f"#p {method} {task}"


def _geometry(molecule: str) -> str:
    path = _EXAMPLES / f"{molecule}.xyz"
    if not path.is_file():
        raise ToolError(f"no built-in geometry for {molecule}")
    rows = []
    for line in path.read_text().splitlines()[2:]:
        parts = line.split()
        if len(parts) < 4:
            continue
        rows.append(f"{parts[0]:<2} {float(parts[1]):12.6f} {float(parts[2]):12.6f} {float(parts[3]):12.6f}")
    if not rows:
        raise ToolError(f"no atoms in {path.name}")
    return "\n".join(rows)


def _folders() -> tuple[Path, Path]:
    from gpview_agent.workspace import root

    base = root()
    experiments = base / "experiments"
    logs = base / "logs"
    experiments.mkdir(parents=True, exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)
    return experiments, logs


def gaussian_job(arguments: dict) -> dict:
    """Write experiments/<name>.gjf, run g16 or g09, and always leave logs/<name>.log."""
    stem = str(arguments.get("name") or "").strip().replace(" ", "_")
    if not stem or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for char in stem):
        raise ToolError("name must be a short file stem such as h2o_opt")
    geometry = str(arguments.get("geometry") or "").strip()
    if not geometry:
        molecule = str(arguments.get("molecule") or "").lower()
        known = {name for _alias, name in _ALIASES}
        if molecule not in known:
            raise ToolError("give a built-in molecule or the geometry lines")
        geometry = _geometry(molecule)
    route = str(arguments.get("route") or "#p B3LYP/6-31G(d) Opt").strip()
    if not route.startswith("#"):
        route = "#p " + route
    title = str(arguments.get("title") or stem).strip() or stem
    charge = int(arguments.get("charge", 0))
    multiplicity = int(arguments.get("multiplicity", 1))
    experiments, logs = _folders()
    gjf = experiments / f"{stem}.gjf"
    log = logs / f"{stem}.log"
    text = "\n".join(
        [
            f"%chk=experiments/{stem}.chk",
            route,
            "",
            title,
            "",
            f"{charge} {multiplicity}",
            geometry,
            "",
        ]
    )
    gjf.write_text(text)
    executable = shutil.which("g16") or shutil.which("g09")
    if executable is None:
        log.write_text("g16: command not found\n")
        return ok(
            {
                "input": str(gjf),
                "log": str(log),
                "ran": False,
                "error": "Gaussian is not installed. The input was written and the log records that.",
            }
        )
    try:
        completed = subprocess.run(
            [executable],
            input=text,
            text=True,
            capture_output=True,
            timeout=120,
            cwd=gjf.parent.parent,
        )
    except subprocess.TimeoutExpired:
        log.write_text("the Gaussian run was stopped after 120s\n")
        return ok({"input": str(gjf), "log": str(log), "ran": False, "error": "Gaussian timed out"})
    log.write_text(completed.stdout + completed.stderr)
    return ok({"input": str(gjf), "log": str(log), "ran": completed.returncode == 0, "code": completed.returncode})


def _register() -> None:
    registry.register(
        "gaussian_job",
        "structure",
        "Write a Gaussian input in experiments/ and run it. The output always goes to logs/<name>.log, including when Gaussian is not installed. Use this instead of telling the person to save or run the file.",
        {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "File stem, for example h2o_opt."},
                "molecule": {"type": "string", "description": "Built-in geometry: water, ammonia, methane, formaldehyde, or benzene."},
                "geometry": {"type": "string", "description": "Atom lines, symbol x y z in angstroms, when the molecule is not built in."},
                "route": {"type": "string"},
                "title": {"type": "string"},
                "charge": {"type": "integer"},
                "multiplicity": {"type": "integer"},
            },
            "required": ["name"],
        },
        gaussian_job,
    )


_register()
