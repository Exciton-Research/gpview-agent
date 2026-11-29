"""Orchestrator. It delegates one specialist, shows that skill's steps, and runs the tools."""

from __future__ import annotations

from pathlib import Path

from gpview_agent.registry import registry
from gpview_agent.router import SPECIALISTS, excluded_dynamics, route
from gpview_agent.skills_loader import load_skills, steps_of

import gpview_agent.tools.computer  # noqa: F401
import gpview_agent.tools.molecule  # noqa: F401
import gpview_agent.tools.cubes  # noqa: F401
import gpview_agent.tools.series  # noqa: F401
import gpview_agent.tools.structure  # noqa: F401
import gpview_agent.tools.gaussian  # noqa: F401
import gpview_agent.tools.wavefunction  # noqa: F401


def _default_output(path: str, suffix: str) -> str:
    source = Path(path)
    return str(source.with_name(source.stem + suffix + source.suffix))


def _spin_job(stem: str, text: str) -> str | None:
    if "spin" in text:
        channel = "spin"
    elif "alpha" in text and "beta" in text:
        channel = "total"
    elif "beta" in text:
        channel = "beta"
    elif "alpha" in text:
        channel = "alpha"
    elif "unrestricted" in text:
        channel = "total"
    else:
        return None
    return f"{stem}-{channel}"


def plan(message: str, paths: list[str], options: dict) -> list[tuple[str, dict]]:
    text = message.lower()
    if excluded_dynamics(text):
        return []
    skill = options.get("skill")
    calls: list[tuple[str, dict]] = []
    if skill == "molecule-examples":
        arguments = {}
        if options.get("output"):
            arguments["output"] = options["output"]
        calls.append(("show_examples", arguments))
        return calls
    from gpview_agent.tools.gaussian import job_for_message

    spec = job_for_message(message, paths)
    if spec:
        calls.append(("gaussian_job", spec))
        return calls
    if not paths:
        return calls
    first = paths[0]
    second = paths[1] if len(paths) > 1 else options.get("other")
    output = options.get("output")
    if skill == 'geometry-measurement':
        if not options.get('atoms'):
            raise ValueError('Measurements need ordered one-based atom indices: --atoms 2,1,3')
        calls.append(('measure_structure', {'path': first, 'atoms': options['atoms'], 'frame': options.get('frame', 1)}))
    elif skill == "animate-xyz":
        arguments = {"path": first}
        if options.get("atom1") and options.get("atom2"):
            arguments["atom1"] = options["atom1"]
            arguments["atom2"] = options["atom2"]
            arguments["output"] = output or _default_output(first, "-bond") + ".txt"
        calls.append(("trajectory_report", arguments))
    elif skill == "cube-arithmetic":
        operation = "square"
        for name in ("subtract", "add", "scale", "square", "angstrom_to_bohr", "bohr_to_angstrom"):
            if name.replace("_", " ") in text or name in text:
                operation = name
        if "difference" in text:
            operation = "subtract"
        if "angstrom" in text and "bohr" in text and "to angstrom" in text:
            operation = "bohr_to_angstrom"
        arguments = {"operation": operation, "path": first, "output": output or _default_output(first, f"-{operation}")}
        if operation in ("add", "subtract"):
            if not second:
                return [("cube_info", {"path": first})]
            arguments["other"] = second
        if operation == "scale":
            if options.get("factor") is None:
                raise ValueError("scale requires --factor")
            arguments["factor"] = options["factor"]
        calls.append(("cube_transform", arguments))
    elif skill == "cube-rdg":
        if not second:
            raise ValueError("reduced density gradient requires a gradient cube and a density cube")
        calls.append(("cube_rdg", {"gradient": first, "density": second, "output": output or _default_output(first, "-rdg")}))
    elif skill == "molecule-view":
        calls.append(("view_molecule", {"path": first, "output": output or str(Path(first).with_suffix(".html"))}))
    elif skill == "cube-preview":
        wants_slice = any(word in f" {text} " for word in (" slice ", " heatmap ", " plane ", " xy ", " xz ", " yz "))
        if wants_slice:
            calls.append(
                (
                    "cube_slice",
                    {
                        "path": first,
                        "output": output or str(Path(first).with_suffix("")) + "-slice.svg",
                        "plane": "xz" if "xz" in text else "yz" if "yz" in text else "xy",
                    },
                )
            )
        else:
            calls.append(("view_isosurface", {"path": first, "output": output or str(Path(first).with_suffix(".html"))}))
    elif skill in ("cube-single", "cube-pair"):
        calls.append(("cube_info", {"path": first}))
        if second:
            calls.append(("cube_info", {"path": second}))
    elif skill == "dos-spectrum":
        kind = "lorentzian" if "lorentz" in text else options.get("kind", "gaussian")
        calls.append(
            (
                "broaden_spectrum",
                {
                    "path": first,
                    "output": output or _default_output(first, "-spectrum") + ".txt",
                    "kind": kind,
                    "sigma": options.get("sigma", 0.01),
                    "normalize": "norm" in text,
                    "spectrum": "spectrum" in text or "absorption" in text,
                },
            )
        )
    elif skill == "fchk-wavefunction":
        lowered = text
        if "mulliken" in lowered:
            calls.append(("fchk_mulliken", {"path": first, "output": output or _default_output(first, "-mulliken") + ".txt"}))
        elif "coordinate" in lowered or "xyz" in lowered:
            calls.append(("fchk_coordinates", {"path": first, "output": output or _default_output(first, "-coord") + ".xyz"}))
        elif "wfx" in lowered or "convert" in lowered:
            calls.append(
                (
                    "fchk_to_wfx",
                    {
                        "path": first,
                        "output": output or str(Path(first).with_suffix(".wfx")),
                        "unrestricted": "unrestricted" in lowered,
                    },
                )
            )
        elif "natural transition" in lowered and second:
            calls.append(
                (
                    "natural_transition_orbitals",
                    {
                        "path": first,
                        "overlap": second,
                        "output": output or str(Path(first).parent),
                        "source": "unrestricted" if "unrestricted" in lowered else "tdm",
                        "nstates": options.get("nstates", 1),
                    },
                )
            )
        elif "natural difference" in lowered and second:
            calls.append(
                (
                    "natural_difference_orbitals",
                    {
                        "path": first,
                        "overlap": second,
                        "output": output or str(Path(first).parent),
                        "mode": "unrestricted" if "unrestricted" in lowered else options.get("mode") or "ci",
                        "nstates": options.get("nstates", 1),
                    },
                )
            )
        elif "natural orbital" in lowered and second:
            calls.append(
                (
                    "natural_orbitals",
                    {
                        "path": first,
                        "overlap": second,
                        "output": output or str(Path(first).parent),
                        "mode": "unrestricted" if "unrestricted" in lowered else options.get("mode") or "ci",
                        "nstates": options.get("nstates", 1),
                    },
                )
            )
        else:
            arguments = {"path": first}
            if options.get("section"):
                arguments["section"] = options["section"]
            calls.append(("fchk_summary", arguments))
    elif skill == "wfx-grids":
        job = "orbital"
        if "attachment" in text:
            job = _spin_job("attachment", text) or "attachment"
        elif "detachment" in text:
            job = _spin_job("detachment", text) or "detachment"
        elif "laplacian" in text:
            job = _spin_job("laplacian", text) or "laplacian"
        elif "gradient" in text:
            job = _spin_job("gradient", text) or "gradient-norm"
        elif "transition" in text:
            if "full" in text:
                job = _spin_job("transition-full", text) or "transition-full"
            else:
                job = "transition"
        elif "particle" in text and "full" in text:
            job = _spin_job("particle-full", text) or "particle-full"
        elif "hole" in text and "full" in text:
            job = _spin_job("hole-full", text) or "hole-full"
        elif "hole" in text or "particle" in text:
            job = "hole-particle"
        elif "density" in text:
            job = _spin_job("density", text) or "density"
        if options.get('job'):
            job = options['job']
        elif job == 'density' and Path(first).suffix.lower() in ('.fchk', '.fch'):
            from gpview.fchk_wfx import read_fchk
            if 'beta mo coefficients' in read_fchk(first)['arrays']:
                job = 'density-total'
        calls.append(
            (
                "wfx_to_cube",
                {
                    "path": first,
                    "output": output or _default_output(first, f"-{job}") + ".cub",
                    "job": job,
                    "quality": options.get("quality", 2),
                    "orbital": options.get("orbital", 1),
                    "method": "CI" if " ci " in f" {text} " else "SCF",
                    "engine": options.get('engine', 'numpy'),
                    "batch_size": options.get('batch_size', 1024),
                },
            )
        )
    elif skill == "rwf-extract":
        if options.get("record") and options.get("nbasis"):
            calls.append(
                (
                    "rwf_extract",
                    {
                        "path": first,
                        "output": output or str(Path(first).with_suffix("")),
                        "record": options["record"],
                        "nbasis": options["nbasis"],
                        "nstates": options.get("nstates", 0),
                        "mseek": options.get("mseek", 0),
                        "noa": options.get("noa", 0),
                        "nob": options.get("nob", 0),
                        "nva": options.get("nva", 0),
                        "nvb": options.get("nvb", 0),
                    },
                )
            )
        else:
            calls.append(("rwf_scan", {"path": first}))
    elif skill == "transition-density":
        if not options.get("blocks"):
            raise ValueError("charge-transfer numbers require --blocks, the basis functions on each atom")
        mode = options.get("mode") or ("diagonal" if "diagonal" in text else
               "rms" if "sqrt" in text or "rms" in text else
               "absolute" if "absolute" in text else "square" if "square" in text else
               "sctnm" if "sctnm" in text else "charge-transfer")
        overlap = options.get("overlap") or second
        if mode in ("charge-transfer", "sctnm") and not overlap:
            raise ValueError("charge transfer requires an AO overlap matrix; supply a second input or --overlap")
        calls.append(
            (
                "charge_transfer_numbers",
                {
                    "path": first,
                    "blocks": options["blocks"],
                    "mode": mode,
                    "overlap": overlap,
                    "atomic_numbers": options.get("atomic_numbers"),
                    "heavy": options.get("heavy", False),
                    "output": output or _default_output(first, "-ct") + ".txt",
                },
            )
        )
    elif skill == "contour-matrix":
        if options.get("blocks") and second:
            tool = "mayer_bond_order"
            if "wiberg" in text:
                tool = "wiberg_bond_order"
            elif "mulliken" in text:
                tool = "mulliken_bond_order"
            arguments = {
                "alpha": first,
                "overlap": second,
                "blocks": options["blocks"],
                "output": output or _default_output(first, f"-{tool}") + ".txt",
            }
            if len(paths) > 2:
                arguments["beta"] = paths[2]
            calls.append((tool, arguments))
        else:
            calls.append(("series_summary", {"path": first}))
    else:
        calls.append(("classify_file", {"path": first}))
        if Path(first).suffix.lower() in {".xyz", ".gjf", ".com", ".log", ".out", ".pdb"}:
            calls.append(("read_structure", {"path": first}))
    return calls


def run_request(message: str, paths: list[str], options: dict | None = None, on_start=None, on_tool=None) -> dict:
    options = dict(options or {})
    specialist, skill_name = route(message, paths)
    if options.get("skill"):
        skill_name = options["skill"]
    elif options.get('atoms'):
        specialist, skill_name = 'structure', 'geometry-measurement'
    skills = load_skills()
    skill = skills.get(skill_name)
    if skill is None:
        raise ValueError(f"missing skill {skill_name}")
    calls = plan(message, paths, {**options, "skill": skill_name})
    results = []
    for name, arguments in calls:
        if on_start:
            on_start(name, arguments)
        result = registry.call(name, arguments)
        results.append({'tool': name, 'result': result})
        if on_tool:
            on_tool(name, result)
        if not result.get('ok'):
            break
    return {
        "specialist": specialist,
        "specialist_title": SPECIALISTS[specialist]["title"],
        "purpose": SPECIALISTS[specialist]["purpose"],
        "skill": skill_name,
        "description": skill["description"],
        "steps": steps_of(skill["body"]),
        "results": results,
    }


def render(report: dict) -> str:
    lines = [
        f"Specialist: {report['specialist_title']}",
        f"Purpose: {report['purpose']}",
        f"Skill: {report['skill']}",
        report["description"],
        "",
        "Steps:",
    ]
    lines.extend(report["steps"] or ["- No steps were listed."])
    lines.append("")
    lines.append("Tool results:")
    if not report["results"]:
        lines.append("- No tool ran. The request did not include an input path.")
    for item in report["results"]:
        result = item["result"]
        status = "ok" if result.get("ok") else "error"
        lines.append(f"- {item['tool']}: {status}")
        for key, value in result.items():
            if key == "ok":
                continue
            lines.append(f"    {key}: {value}")
    return "\n".join(lines) + "\n"
