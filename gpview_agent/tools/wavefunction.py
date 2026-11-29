"""fchk, wfx, rwf-dump, and density-matrix tools translated from the GPView C++ sources."""

from __future__ import annotations

import re
from pathlib import Path

from gpview.constants import BOHR_TO_ANGSTROM
from gpview.density import bond_orders_from_matrices, read_matrix, transition_from_matrix
from gpview.fchk_wfx import read_fchk, _need
from gpview_agent.registry import ToolError, ok, registry
from gpview_agent.rwf import extract_record
from gpview_agent.wfx_eval import wfx_cube


def _tokens(text: str) -> list[str]:
    return text.replace("D", "E").replace("d", "e").split()


def fchk_summary(arguments: dict) -> dict:
    parsed = read_fchk(arguments["path"])
    lines = Path(arguments["path"]).read_text(errors="replace").splitlines()
    scalars = {}
    arrays = []
    index = 0
    while index < len(lines):
        line = lines[index]
        match = re.match(
            r"^(.*?)\s+([IR])\s+(?:N=\s*(\d+)|([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[EeDd][+-]?\d+)?))\s*$",
            line.strip(),
        )
        if not match:
            index += 1
            continue
        label = re.sub(r"\s+", " ", match.group(1).strip())
        kind = match.group(2)
        if match.group(3):
            count = int(match.group(3))
            arrays.append({"label": label, "type": kind, "count": count})
            index += 1
        else:
            scalars[label] = parsed["scalars"][label.lower()]
            index += 1
    wanted = arguments.get("section")
    section = None
    if wanted:
        section = next((item for item in arrays if item["label"].lower() == wanted.lower()), None)
        scalar = next((key for key in scalars if key.lower() == wanted.lower()), None)
        if section is None and scalar is None:
            raise ToolError(f"fchk section not found: {wanted}")
        if scalar is not None:
            section = {"label": scalar, "value": scalars[scalar]}
    return ok(
        {
            "path": arguments["path"],
            "scalars": scalars,
            "arrays": arrays,
            "section": section,
            "grid_evaluation": "not run",
            "supported_shells_in_gpview_manual": "restricted closed shell and unrestricted; restricted open shell is unavailable",
        }
    )


def wfx_summary(arguments: dict) -> dict:
    text = Path(arguments["path"]).read_text(errors="replace")
    tags = [
        "Number of Nuclei",
        "Number of Occupied Molecular Orbitals",
        "Number of Perturbations",
        "Net Charge",
        "Number of Electrons",
        "Number of Alpha Electrons",
        "Number of Beta Electrons",
        "Electronic Spin Multiplicity",
        "Number of Core Electrons",
        "Number of Primitives",
    ]
    found = {}
    for tag in tags:
        match = re.search(rf"<{re.escape(tag)}>\s*(.*?)\s*</{re.escape(tag)}>", text, re.S)
        if match:
            raw = match.group(1).strip().split()
            found[tag] = raw[0] if len(raw) == 1 else raw
    primitive_types = re.findall(r"<Primitive Types>\s*(.*?)\s*</Primitive Types>", text, re.S)
    types = sorted({int(token) for token in _tokens(primitive_types[0])}) if primitive_types else []
    return ok(
        {
            "path": arguments["path"],
            "fields": found,
            "primitive_types": types,
            "grid_evaluation": "not run",
            "note": "Orbital, density, NTO, hole, particle, and Laplacian cubes are described by the wfx-grids skill and are not evaluated here.",
        }
    )


def rwf_scan(arguments: dict) -> dict:
    records = []
    current = None
    for line in Path(arguments["path"]).read_text(errors="replace").splitlines():
        record = re.search(r"record\s+(\d+)", line, re.I)
        if record:
            current = {"record": int(record.group(1)), "length": None}
            records.append(current)
        length = re.search(r"length\s*=\s*(\d+)", line, re.I)
        if length and current is not None and current["length"] is None:
            current["length"] = int(length.group(1))
    if not records:
        raise ToolError("no rwf dump record headers found; this tool reads text dumps, not binary rwf files")
    return ok({"path": arguments["path"], "records": records, "format": "text rwfdump"})


def _bond_order(arguments: dict, kind: str) -> dict:
    alpha = read_matrix(arguments["alpha"])
    overlap = read_matrix(arguments["overlap"])
    beta = read_matrix(arguments["beta"]) if arguments.get("beta") else None
    matrix = bond_orders_from_matrices(alpha, overlap, arguments["blocks"], kind, beta)
    bonds = [{"atom1": i + 1, "atom2": j + 1, kind: float(matrix[i, j])}
             for i in range(len(matrix)) for j in range(i + 1, len(matrix))
             if matrix[i, j] != 0]
    output = arguments.get("output")
    if output:
        lines = [f"{b['atom1']:5d} {b['atom2']:5d} {b[kind]:14.8f}" for b in bonds]
        Path(output).write_text("\n".join(lines) + ("\n" if lines else ""))
    return ok({"bonds": bonds, "output": output, "natoms": len(matrix), "nbasis": len(alpha)})


def mayer_bond_order(arguments: dict) -> dict:
    return _bond_order(arguments, "mayer")


def wiberg_bond_order(arguments: dict) -> dict:
    return _bond_order(arguments, "wiberg")


def mulliken_bond_order(arguments: dict) -> dict:
    return _bond_order(arguments, "mulliken")


def charge_transfer_numbers(arguments: dict) -> dict:
    values = read_matrix(arguments["path"])
    overlap = read_matrix(arguments["overlap"]) if arguments.get("overlap") else None
    mode = arguments.get("mode", "charge-transfer")
    matrix = transition_from_matrix(values, arguments["blocks"], overlap, mode,
                                    arguments.get("atomic_numbers"), bool(arguments.get("heavy", False)))
    output = arguments.get("output")
    if output:
        body = [" ".join(f"{value:14.8f}" for value in row) for row in matrix]
        Path(output).write_text("\n".join(body) + "\n")
    return ok({"mode": mode, "natoms": len(matrix), "sum": float(matrix.sum()),
               "matrix": matrix.tolist(), "output": output})


def _fchk_array(path: Path, label: str) -> list[float]:
    return _need(read_fchk(path), label.lower(), array=True)


def fchk_coordinates(arguments: dict) -> dict:
    path = Path(arguments["path"])
    numbers = [int(value) for value in _fchk_array(path, "Atomic numbers")]
    coordinates = _fchk_array(path, "Current cartesian coordinates")
    output = Path(arguments["output"])
    lines = [f"{len(numbers):4d}", "ANG   0"]
    for index, atomic_number in enumerate(numbers):
        x = coordinates[3 * index] * BOHR_TO_ANGSTROM
        y = coordinates[3 * index + 1] * BOHR_TO_ANGSTROM
        z = coordinates[3 * index + 2] * BOHR_TO_ANGSTROM
        lines.append(f"{atomic_number:5d}{x:12.6f}{y:12.6f}{z:12.6f}")
    output.write_text("\n".join(lines) + "\n")
    return ok({"output": str(output), "natoms": len(numbers), "units": "angstrom"})


def fchk_mulliken(arguments: dict) -> dict:
    charges = _fchk_array(Path(arguments["path"]), "Mulliken Charges")
    output = Path(arguments["output"])
    output.write_text("\n".join(f"{value:14.8f}" for value in charges) + "\n")
    return ok({"output": str(output), "natoms": len(charges), "sum": sum(charges)})


def wfx_to_cube(arguments: dict) -> dict:
    """Use the same validated FCHK-to-grid pipeline as the desktop."""
    from gpview.analysis import parser, run
    from gpview.workbench import analysis_plan

    source = Path(arguments['path'])
    if source.suffix.lower() not in ('.fchk', '.fch', '.wfx'):
        raise ToolError('Choose an FCHK or WFX input for a wavefunction grid')
    quality = int(arguments.get('quality', 2))
    engine = arguments.get('engine', 'numpy')
    method = arguments.get('method', 'SCF')
    batch_size = int(arguments.get('batch_size', 1024))
    if quality not in (0, 1, 2) or engine not in ('numpy', 'scalar') or method not in ('SCF', 'CI') or batch_size < 1:
        raise ToolError('Grid needs quality 0–2, engine numpy/scalar, method SCF/CI and a positive batch size')
    stages = analysis_plan('grid', source, arguments['output'], {
        'job': arguments['job'], 'quality': quality,
        'orbital': int(arguments.get('orbital', 1)), 'method': method})
    output = Path(arguments['output']).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    files = []
    for stage in stages:
        if stage[0] == 'grid':
            stage += ['--engine', engine, '--batch-size', str(batch_size)]
        result = run(parser().parse_args(stage))
        files.append(str(Path(stage[stage.index('-o')+1])))
    return ok({**result, 'files': files, 'engine': engine})


def rwf_extract(arguments: dict) -> dict:
    return extract_record(
        arguments["path"],
        arguments["output"],
        int(arguments["record"]),
        int(arguments["nbasis"]),
        int(arguments.get("nstates", 0)),
        int(arguments.get("mseek", 0)),
        int(arguments.get("noa", 0)),
        int(arguments.get("nob", 0)),
        int(arguments.get("nva", 0)),
        int(arguments.get("nvb", 0)),
    )


def fchk_to_wfx(arguments: dict) -> dict:
    from gpview_agent.fchk_wfx import fchk_to_wfx as convert

    return ok(convert(arguments["path"], arguments["output"], bool(arguments.get("unrestricted", False))))


def natural_orbitals(arguments: dict) -> dict:
    from gpview_agent.fchk_wfx import natural_orbitals as convert

    return ok(
        convert(
            arguments["path"],
            arguments["overlap"],
            arguments["output"],
            arguments.get("mode", "ci"),
            int(arguments.get("nstates", 1)),
        )
    )


def natural_difference_orbitals(arguments: dict) -> dict:
    from gpview_agent.fchk_wfx import natural_difference_orbitals as convert

    return ok(
        convert(
            arguments["path"],
            arguments["overlap"],
            arguments["output"],
            arguments.get("mode", "ci"),
            int(arguments.get("nstates", 1)),
        )
    )


def natural_transition_orbitals(arguments: dict) -> dict:
    from gpview_agent.fchk_wfx import (
        natural_transition_cis,
        natural_transition_tdm,
        natural_transition_unrestricted,
        nto_from_energies,
    )

    source = arguments.get("source", "cis")
    if source == "unrestricted":
        result = natural_transition_unrestricted(
            arguments["path"],
            arguments["overlap"],
            arguments["output"],
            int(arguments.get("nstates", 1)),
            int(arguments.get("nfc", 0)),
            int(arguments.get("nfv", 0)),
            int(arguments.get("noa", 0)),
            int(arguments.get("nva", 0)),
            int(arguments.get("nob", 0)),
            int(arguments.get("nvb", 0)),
        )
    elif source == "tdm":
        result = natural_transition_tdm(
            arguments["path"],
            arguments["overlap"],
            arguments["output"],
            int(arguments.get("nstates", 1)),
            int(arguments.get("nfc", 0)),
            int(arguments.get("nfv", 0)),
            int(arguments.get("noa", 0)),
            int(arguments.get("nva", 0)),
        )
    elif source == "energies":
        result = nto_from_energies(arguments["path"], arguments["output"])
    elif source == "cis":
        result = natural_transition_cis(
            arguments["path"],
            arguments["x_plus_y"],
            arguments["x_minus_y"],
            arguments["output"],
            int(arguments.get("nfc", 0)),
            int(arguments.get("nfv", 0)),
            int(arguments.get("noa", 0)),
            int(arguments.get("nva", 0)),
        )
    else:
        raise ToolError(f"unknown NTO source {source}")
    return ok(result)


def _register() -> None:
    registry.register(
        "fchk_summary",
        "wavefunction",
        "List scalar fields and array sections in a Gaussian fchk file. Does not build orbitals or cubes.",
        {
            "type": "object",
            "properties": {"path": {"type": "string"}, "section": {"type": "string"}},
            "required": ["path"],
        },
        fchk_summary,
    )
    registry.register(
        "wfx_summary",
        "wavefunction",
        "Read wfx counts and primitive types. Does not evaluate orbital or density grids.",
        {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
        wfx_summary,
    )
    registry.register(
        "rwf_scan",
        "wavefunction",
        "List record numbers and lengths in a text Gaussian rwfdump. Rejects a binary rwf.",
        {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
        rwf_scan,
    )
    registry.register(
        "mayer_bond_order",
        "density",
        "Mayer bond orders from alpha and optional beta density matrices, a lower-triangular or square overlap, and basis functions per atom.",
        {
            "type": "object",
            "properties": {
                "alpha": {"type": "string"},
                "beta": {"type": "string"},
                "overlap": {"type": "string"},
                "blocks": {"type": "array", "items": {"type": "integer"}},
                "output": {"type": "string"},
            },
            "required": ["alpha", "overlap", "blocks"],
        },
        mayer_bond_order,
    )
    registry.register(
        "charge_transfer_numbers",
        "density",
        "Reduce an AO transition density into atom blocks using GPView. Charge-transfer and sctnm require overlap; heavy/sctnm also require atomic_numbers. RMS, square, absolute and diagonal are unweighted contractions.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "blocks": {"type": "array", "items": {"type": "integer"}},
                "mode": {"type": "string", "enum": ["charge-transfer", "sctnm", "square", "absolute", "rms", "diagonal"]},
                "overlap": {"type": "string"},
                "atomic_numbers": {"type": "array", "items": {"type": "integer"}},
                "heavy": {"type": "boolean"},
                "output": {"type": "string"},
            },
            "required": ["path", "blocks"],
        },
        charge_transfer_numbers,
    )
    bond = {
        "type": "object",
        "properties": {
            "alpha": {"type": "string"},
            "beta": {"type": "string"},
            "overlap": {"type": "string"},
            "blocks": {"type": "array", "items": {"type": "integer"}},
            "output": {"type": "string"},
        },
        "required": ["alpha", "overlap", "blocks"],
    }
    registry.register(
        "wiberg_bond_order",
        "density",
        "Wiberg bond orders. The overlap is replaced by its symmetric square root before the Mayer contraction, matching AnaDensityMatrix option 1.",
        bond,
        wiberg_bond_order,
    )
    registry.register(
        "mulliken_bond_order",
        "density",
        "Mulliken bond orders from density and overlap blocks, matching AnaDensityMatrix option 2.",
        bond,
        mulliken_bond_order,
    )
    registry.register(
        "fchk_coordinates",
        "wavefunction",
        "Write Current cartesian coordinates from an fchk file to xyz, converting bohr to angstrom with the shared GPView constant.",
        {
            "type": "object",
            "properties": {"path": {"type": "string"}, "output": {"type": "string"}},
            "required": ["path", "output"],
        },
        fchk_coordinates,
    )
    registry.register(
        "fchk_mulliken",
        "wavefunction",
        "Write Mulliken Charges from an fchk file.",
        {
            "type": "object",
            "properties": {"path": {"type": "string"}, "output": {"type": "string"}},
            "required": ["path", "output"],
        },
        fchk_mulliken,
    )
    registry.register(
        "wfx_to_cube",
        "wavefunction",
        "Create a cube from FCHK or WFX using the shared desktop pipeline. FCHK is converted automatically, preserving unrestricted alpha/beta coefficients. Use density-total for a UHF total density. NumPy batching is the default; scalar is the reference engine.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "output": {"type": "string"},
                "job": {"type": "string"},
                "quality": {"type": "integer", "enum": [0, 1, 2]},
                "orbital": {"type": "integer", "minimum": 1},
                "method": {"type": "string", "enum": ["SCF", "CI"]},
                "engine": {"type": "string", "enum": ["numpy", "scalar"]},
                "batch_size": {"type": "integer", "minimum": 1},
            },
            "required": ["path", "output", "job"],
        },
        wfx_to_cube,
    )
    registry.register(
        "rwf_extract",
        "wavefunction",
        "Extract one text rwfdump record using the ReadG09rwf.cpp length checks and output names.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "output": {"type": "string"},
                "record": {"type": "integer"},
                "nbasis": {"type": "integer"},
                "nstates": {"type": "integer"},
                "mseek": {"type": "integer"},
                "noa": {"type": "integer"},
                "nob": {"type": "integer"},
                "nva": {"type": "integer"},
                "nvb": {"type": "integer"},
            },
            "required": ["path", "output", "record", "nbasis"],
        },
        rwf_extract,
    )
    registry.register(
        "fchk_to_wfx",
        "wavefunction",
        "Expand fchk shells into a wfx file. Restricted writes one Alpha and Beta set. Unrestricted writes Alpha then Beta.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "output": {"type": "string"},
                "unrestricted": {"type": "boolean"},
            },
            "required": ["path", "output"],
        },
        fchk_to_wfx,
    )
    registry.register(
        "natural_orbitals",
        "wavefunction",
        "Diagonalize a CI or state density in the Löwdin basis and write the reversed natural orbitals.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "overlap": {"type": "string"},
                "output": {"type": "string"},
                "mode": {"type": "string"},
                "nstates": {"type": "integer"},
            },
            "required": ["path", "overlap", "output"],
        },
        natural_orbitals,
    )
    registry.register(
        "natural_difference_orbitals",
        "wavefunction",
        "Diagonalize the difference between a CI density and the SCF density. Eigenvalues stay in ascending order.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "overlap": {"type": "string"},
                "output": {"type": "string"},
                "mode": {"type": "string"},
                "nstates": {"type": "integer"},
            },
            "required": ["path", "overlap", "output"],
        },
        natural_difference_orbitals,
    )
    registry.register(
        "natural_transition_orbitals",
        "wavefunction",
        "Build NTOs from X+Y and X-Y, from an AO transition density, or from alpha orbital energies.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "output": {"type": "string"},
                "source": {"type": "string", "enum": ["cis", "tdm", "unrestricted", "energies"]},
                "overlap": {"type": "string"},
                "x_plus_y": {"type": "string"},
                "x_minus_y": {"type": "string"},
                "nfc": {"type": "integer"},
                "nfv": {"type": "integer"},
                "noa": {"type": "integer"},
                "nva": {"type": "integer"},
                "nob": {"type": "integer"},
                "nvb": {"type": "integer"},
                "nstates": {"type": "integer"},
            },
            "required": ["path", "output"],
        },
        natural_transition_orbitals,
    )


_register()
