"""Spectra, DOS, and NA-ESMD text series."""

from __future__ import annotations

import math
from pathlib import Path

from gpview_agent.registry import ToolError, ok, registry


def _rows(path: Path) -> list[list[float]]:
    rows = []
    for line in path.read_text(errors="replace").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        values = []
        for token in line.split():
            try:
                values.append(float(token.replace("D", "E").replace("d", "e")))
            except ValueError:
                continue
        if values:
            rows.append(values)
    if not rows:
        raise ToolError(f"no numeric rows in {path}")
    return rows


def broaden_spectrum(arguments: dict) -> dict:
    rows = _rows(Path(arguments["path"]))
    energies = [row[0] for row in rows]
    sigma = float(arguments.get("sigma", 0.2))
    if sigma <= 1.0e-10:
        sigma = 0.01
    kind = arguments.get("kind", "gaussian")
    normalize = bool(arguments.get("normalize", False))
    low = min(energies)
    high = max(energies)
    span = high - low
    low -= span * sigma + 0.1
    high += span * sigma + 0.1
    count = 1000
    ys = []
    xs = []
    for index in range(count):
        position = low + (high - low) * index / count
        total = 0.0
        for energy in energies:
            delta = position - energy
            if kind == "lorentzian":
                total += sigma * sigma / (delta * delta + sigma * sigma)
            elif kind == "gaussian":
                total += math.exp(-(delta * delta) / (2.0 * sigma * sigma))
            else:
                raise ToolError("kind must be gaussian or lorentzian")
        xs.append(position)
        ys.append(total)
    if normalize:
        peak = max(ys) or 1.0
        ys = [value / peak for value in ys]
    output = arguments["output"]
    body = [f"{x:16.8f} {y:16.8e}" for x, y in zip(xs, ys)]
    Path(output).write_text("\n".join(body) + "\n")
    return ok(
        {
            "output": output,
            "kind": kind,
            "sigma": sigma,
            "points": count,
            "peaks": len(energies),
            "minimum": min(ys),
            "maximum": max(ys),
            "note": "Lorentzian matches GPView and is not divided by pi.",
        }
    )


def series_summary(arguments: dict) -> dict:
    path = Path(arguments["path"])
    rows = _rows(path)
    width = max(len(row) for row in rows)
    columns = []
    for index in range(width):
        column = [row[index] for row in rows if len(row) > index]
        columns.append({"index": index, "count": len(column), "minimum": min(column), "maximum": max(column)})
    return ok({"path": str(path), "rows": len(rows), "columns": columns})


def naesmd_report(arguments: dict) -> dict:
    root = Path(arguments["path"])
    if not root.is_dir():
        raise ToolError("NA-ESMD input must be a directory")
    expected = {
        "geometry": "gpv_geom_ang.xyz",
        "energies": "gpv_en.txt",
        "populations": "gpv_popu.txt",
        "couplings": "gpv_nact_plot.txt",
        "hop_probability": "gpv_prob.txt",
    }
    present = {name: str(root / filename) for name, filename in expected.items() if (root / filename).exists()}
    missing = [filename for filename in expected.values() if not (root / filename).exists()]
    summaries = {}
    for name, filename in present.items():
        if name == "geometry":
            from gpview_agent.tools.structure import trajectory_report

            summaries[name] = trajectory_report({"path": filename})
        else:
            summaries[name] = series_summary({"path": filename})
    return ok({"path": str(root), "present": present, "missing": missing, "series": summaries})


def _register() -> None:
    registry.register(
        "broaden_spectrum",
        "spectra",
        "Broaden a one-column energy list with the GPView Gaussian or Lorentzian sum on 1000 points.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "output": {"type": "string"},
                "kind": {"type": "string", "enum": ["gaussian", "lorentzian"]},
                "sigma": {"type": "number"},
                "normalize": {"type": "boolean"},
            },
            "required": ["path", "output"],
        },
        broaden_spectrum,
    )
    registry.register(
        "series_summary",
        "animation",
        "Summarize a whitespace numeric table such as gpv_en.txt, gpv_popu.txt, gpv_nact_plot.txt, or gpv_prob.txt.",
        {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
        series_summary,
    )
    registry.register(
        "naesmd_report",
        "animation",
        "Inspect one NA-ESMD directory for gpv_geom_ang.xyz, gpv_en.txt, gpv_popu.txt, gpv_nact_plot.txt, and gpv_prob.txt.",
        {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
        naesmd_report,
    )


_register()
