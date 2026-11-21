"""Write a Gaussian input under experiments/ and the run log under logs/."""

from __future__ import annotations

import re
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
_OPT_WORDS = {"opt", "optimization", "optimisation", "optimise", "optimize"}
_FREQ_WORDS = {"freq", "frequency", "frequencies"}
_QUESTION = ("how", "what", "why", "explain", "tell me", "describe", "what's", "whats")
_METHODS = (
    ("wb97xd", "wB97XD"),
    ("wb97x", "wB97X"),
    ("cam-b3lyp", "CAM-B3LYP"),
    ("b3lyp", "B3LYP"),
    ("m06-2x", "M06-2X"),
    ("m062x", "M06-2X"),
    ("pbe0", "PBE0"),
    ("mp2", "MP2"),
    ("hf", "HF"),
)
_BASES = (
    ("6-311++g(d,p)", "6-311++G(d,p)"),
    ("6-311+g(d,p)", "6-311+G(d,p)"),
    ("6-311g(d,p)", "6-311G(d,p)"),
    ("6-31+g(d,p)", "6-31+G(d,p)"),
    ("6-31+g(d)", "6-31+G(d)"),
    ("6-31g(d,p)", "6-31G(d,p)"),
    ("6-31g(d)", "6-31G(d)"),
    ("6-31g*", "6-31G*"),
    ("cc-pvtz", "cc-pVTZ"),
    ("cc-pvdz", "cc-pVDZ"),
    ("def2-svp", "def2-SVP"),
    ("sto-3g", "STO-3G"),
)
_EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
_STEM = re.compile(r"^[A-Za-z0-9_-]+$")


def _tokens(message: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", message.lower()))


def _folded(message: str) -> str:
    return " ".join(message.lower().replace("-", " ").split())


def explains_gaussian(message: str) -> bool:
    """A question about Gaussian, not a request to write or run a job."""
    text = _folded(message)
    if not text.startswith(_QUESTION):
        return False
    tokens = _tokens(message)
    return bool(tokens & {"gaussian", "gausian", "gauss", "gjf", "g16", "g09"}) or "gaussian" in text or "gausian" in text


def wants_gaussian_job(message: str) -> bool:
    if explains_gaussian(message):
        return False
    text = _folded(message)
    tokens = _tokens(message)
    if tokens & {"example", "examples"}:
        return False
    mentioned = bool(tokens & {"gaussian", "gausian", "gauss", "gjf", "g16", "g09"}) or "gaussian" in text or "gausian" in text
    if not mentioned:
        return False
    return bool(tokens & {"create", "write", "run", "make", "save", "generate", "build", "opt", "optimize", "optimise", "optimization", "optimisation"})


def job_for_message(message: str, paths: list[str] | None = None) -> dict | None:
    """The gaussian_job arguments for this request, or None when it is not a job."""
    paths = list(paths or [])
    gjfs = [path for path in paths if str(path).lower().endswith(".gjf")]
    tokens = _tokens(message)
    if gjfs and (wants_gaussian_job(message) or tokens & ({"run"} | _OPT_WORDS | _FREQ_WORDS)):
        source = Path(gjfs[0])
        return {"name": source.stem, "path": str(source)}
    if paths or not wants_gaussian_job(message):
        return None
    return job_arguments(message)


def job_arguments(message: str) -> dict | None:
    """Arguments for a built-in molecule. None when the geometry is not one of those."""
    tokens = _tokens(message)
    molecule = next((name for alias, name in _ALIASES if alias in tokens), None)
    if molecule is None:
        return None
    stem = "h2o" if "h2o" in tokens else molecule
    if tokens & _OPT_WORDS and not stem.endswith("_opt"):
        stem += "_opt"
    route = _route(message, tokens)
    title = f"{molecule} geometry optimization" if "Opt" in route else molecule
    return {"name": stem, "molecule": molecule, "route": route, "title": title}


def _route(message: str, tokens: set[str]) -> str:
    compact = re.sub(r"\s+", "", message.lower())
    method = "B3LYP"
    for needle, label in _METHODS:
        if needle in tokens or (len(needle) > 2 and needle in compact):
            method = label
            break
    basis = "6-31G(d)"
    for needle, label in _BASES:
        if needle in compact:
            basis = label
            break
    if tokens & {"sp", "singlepoint"} or "single point" in _folded(message):
        task = "SP"
    else:
        parts = []
        if tokens & _OPT_WORDS:
            parts.append("Opt")
        if tokens & _FREQ_WORDS:
            parts.append("Freq")
        task = " ".join(parts) or "Opt"
    return _with_formcheck(f"#p {method}/{basis} {task}")


def _with_formcheck(route: str) -> str:
    """FormCheck writes the formatted checkpoint next to the .chk file."""
    if re.search(r"formcheck", route, re.I):
        return route
    return route.rstrip() + " FormCheck"


def checkpoint_plan(stem: str, gjf_text: str = "") -> dict:
    """Paths and commands that keep the checkpoint, the formatted checkpoint, and record 633."""
    match = re.search(r"(?im)^%chk=(\S+)", gjf_text)
    chk = match.group(1) if match else f"experiments/{stem}.chk"
    fchk = chk[:-4] + ".fchk" if chk.lower().endswith(".chk") else chk + ".fchk"
    dump = f"logs/{stem}_633.txt"
    return {
        "chk": chk,
        "fchk": fchk,
        "dump": dump,
        "formchk": f"formchk {chk} {fchk}",
        "rwfdump": f"rwfdump {chk} {dump} 633R",
    }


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


def _stem(value: str) -> str:
    stem = value.strip().replace(" ", "_")
    if not stem or _STEM.fullmatch(stem) is None:
        raise ToolError("name must be a short file stem such as h2o_opt")
    return stem


def _collect_log(completed: subprocess.CompletedProcess, produced: list[Path], log: Path) -> str:
    chunks = [completed.stdout or "", completed.stderr or ""]
    for path in produced:
        if path.is_file() and path.resolve() != log.resolve():
            chunks.append(path.read_text())
            path.unlink()
    body = "".join(chunks).strip()
    if not body:
        body = f"Gaussian exited with status {completed.returncode}"
    return body + "\n"


def _remember_checkpoints(payload: dict, plan: dict, workspace: Path) -> dict:
    def located(relative: str) -> str:
        path = Path(relative)
        if path.is_absolute():
            return str(path)
        return str(workspace / relative)

    payload["chk"] = located(plan["chk"])
    payload["fchk"] = located(plan["fchk"])
    payload["formchk"] = plan["formchk"]
    payload["rwfdump"] = plan["rwfdump"]
    return payload


def _append_checkpoint_commands(log: Path, workspace: Path, plan: dict) -> None:
    """Run formchk and rwfdump when the checkpoint exists. Otherwise record the commands."""
    chk = Path(plan["chk"])
    if not chk.is_absolute():
        chk = workspace / chk
    lines = [plan["formchk"], plan["rwfdump"]]
    if chk.is_file():
        lines = []
        for program, args in (
            ("formchk", [plan["chk"], plan["fchk"]]),
            ("rwfdump", [plan["chk"], plan["dump"], "633R"]),
        ):
            command = "formchk" if program == "formchk" else "rwfdump"
            shown = plan["formchk"] if program == "formchk" else plan["rwfdump"]
            executable = shutil.which(command)
            if executable is None:
                lines.append(f"{command}: command not found")
                lines.append(shown)
                continue
            try:
                completed = subprocess.run(
                    [executable, *args],
                    text=True,
                    capture_output=True,
                    timeout=120,
                    cwd=workspace,
                )
            except subprocess.TimeoutExpired:
                lines.append(f"{shown}\n{command} was stopped after 120s")
                continue
            output = f"{completed.stdout or ''}{completed.stderr or ''}".strip()
            lines.append(shown if completed.returncode == 0 else f"{shown}\n{output or command + ' failed'}")
    text = log.read_text() if log.is_file() else ""
    if text and not text.endswith("\n"):
        text += "\n"
    log.write_text(text + "\n".join(lines) + "\n")


def _run_program(executable: str, gjf: Path, log: Path, workspace: Path, plan: dict) -> dict:
    try:
        argument = str(gjf.relative_to(workspace))
    except ValueError:
        argument = str(gjf)
    produced = [workspace / f"{gjf.stem}.log", gjf.with_suffix(".log")]
    before = {path: path.stat().st_mtime_ns for path in produced if path.is_file()}
    try:
        completed = subprocess.run(
            [executable, argument],
            text=True,
            capture_output=True,
            timeout=120,
            cwd=workspace,
        )
    except subprocess.TimeoutExpired as exc:
        partial = f"{exc.stdout or ''}{exc.stderr or ''}".strip()
        log.write_text((partial + "\n") if partial else "the Gaussian run was stopped after 120s\n")
        _append_checkpoint_commands(log, workspace, plan)
        payload = {"input": str(gjf), "log": str(log), "ran": False, "detail": "Gaussian timed out after 120s"}
        return ok(_remember_checkpoints(payload, plan, workspace))
    fresh = [path for path in produced if path.is_file() and before.get(path) != path.stat().st_mtime_ns]
    log.write_text(_collect_log(completed, fresh, log))
    _append_checkpoint_commands(log, workspace, plan)
    ran = completed.returncode == 0
    payload = {"input": str(gjf), "log": str(log), "ran": ran, "code": completed.returncode}
    if not ran:
        payload["detail"] = f"Gaussian exited with status {completed.returncode}. The log is {log.name}."
    return ok(_remember_checkpoints(payload, plan, workspace))


def gaussian_job(arguments: dict) -> dict:
    """Write experiments/<name>.gjf, run g16 or g09, and always leave logs/<name>.log."""
    source = str(arguments.get("path") or arguments.get("input") or "").strip()
    experiments, logs = _folders()
    workspace = experiments.parent
    if source:
        gjf = Path(source).expanduser()
        if not gjf.is_file():
            raise ToolError(f"no Gaussian input at {gjf}")
        stem = _stem(str(arguments.get("name") or gjf.stem))
        log = logs / f"{stem}.log"
        plan = checkpoint_plan(stem, gjf.read_text())
        executable = shutil.which("g16") or shutil.which("g09")
        if executable is None:
            log.write_text("g16: command not found\n")
            _append_checkpoint_commands(log, workspace, plan)
            return ok(
                _remember_checkpoints(
                    {
                        "input": str(gjf),
                        "log": str(log),
                        "ran": False,
                        "detail": "Gaussian is not installed. The input was left in place and the log records the checkpoint commands.",
                    },
                    plan,
                    workspace,
                )
            )
        return _run_program(executable, gjf, log, workspace, plan)
    stem = _stem(str(arguments.get("name") or ""))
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
    route = _with_formcheck(route)
    title = str(arguments.get("title") or stem).strip() or stem
    charge = int(arguments.get("charge", 0))
    multiplicity = int(arguments.get("multiplicity", 1))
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
    plan = checkpoint_plan(stem, text)
    executable = shutil.which("g16") or shutil.which("g09")
    if executable is None:
        log.write_text("g16: command not found\n")
        _append_checkpoint_commands(log, workspace, plan)
        return ok(
            _remember_checkpoints(
                {
                    "input": str(gjf),
                    "log": str(log),
                    "ran": False,
                    "detail": "Gaussian is not installed. The input was written and the log records the checkpoint commands.",
                },
                plan,
                workspace,
            )
        )
    return _run_program(executable, gjf, log, workspace, plan)


def _register() -> None:
    registry.register(
        "gaussian_job",
        "structure",
        "Write a Gaussian input in experiments/ and run it. The input keeps %chk and FormCheck so the .chk and .fchk files stay. The log records formchk and rwfdump <chk> logs/<name>_633.txt 633R. Use this instead of telling the person to save or run the file. Pass path to run an existing gjf without rewriting it.",
        {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "File stem, for example h2o_opt."},
                "molecule": {"type": "string", "description": "Built-in geometry: water, ammonia, methane, formaldehyde, or benzene."},
                "geometry": {"type": "string", "description": "Atom lines, symbol x y z in angstroms, when the molecule is not built in."},
                "path": {"type": "string", "description": "An existing gjf to run without rewriting."},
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
