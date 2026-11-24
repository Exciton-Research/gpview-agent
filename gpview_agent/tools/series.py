"""Spectra and DOS text series."""

from __future__ import annotations

from pathlib import Path

from gpview.spectra import broaden, spectral_peaks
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
    energies, weights = spectral_peaks(arguments["path"], spectrum=bool(arguments.get("spectrum", False)))
    sigma = float(arguments.get("sigma", 0.01))
    kind = arguments.get("kind", "gaussian")
    normalize = bool(arguments.get("normalize", False))
    xs, ys = broaden(energies, weights, sigma, kind, normalize)
    output = arguments["output"]
    body = [f"{x:16.8f} {y:16.8e}" for x, y in zip(xs, ys)]
    Path(output).write_text("\n".join(body) + "\n")
    return ok(
        {
            "output": output,
            "kind": kind,
            "sigma": sigma,
            "points": len(xs),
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


def _register() -> None:
    registry.register(
        "broaden_spectrum",
        "spectra",
        "Broaden DOS energies or a spectrum using the shared GPView 1000-point kernels. Set spectrum for energy/oscillator-strength rows or Gaussian excited states.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "output": {"type": "string"},
                "kind": {"type": "string", "enum": ["gaussian", "lorentzian"]},
                "sigma": {"type": "number"},
                "normalize": {"type": "boolean"},
                "spectrum": {"type": "boolean"},
            },
            "required": ["path", "output"],
        },
        broaden_spectrum,
    )
    registry.register(
        "series_summary",
        "animation",
        "Summarize a whitespace numeric table by row count and column ranges.",
        {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
        series_summary,
    )


_register()
