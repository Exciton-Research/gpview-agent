"""fchk, wfx, rwf-dump, and density-matrix tools translated from the GPView C++ sources."""

from __future__ import annotations

import math
import re
from pathlib import Path

from gpview_agent.cubeio import BOHR_TO_ANGSTROM
from gpview_agent.registry import ToolError, ok, registry
from gpview_agent.rwf import extract_record
from gpview_agent.wfx_eval import wfx_cube


def _tokens(text: str) -> list[str]:
    return text.replace("D", "E").replace("d", "e").split()


def fchk_summary(arguments: dict) -> dict:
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
            index += 1 + (count + 4) // 5
        else:
            raw = match.group(4).replace("D", "E").replace("d", "e")
            scalars[label] = int(raw) if kind == "I" else float(raw)
            index += 1
    wanted = arguments.get("section")
    section = None
    if wanted:
        section = next((item for item in arrays if item["label"].lower() == wanted.lower()), None)
        if section is None and wanted not in scalars:
            raise ToolError(f"fchk section not found: {wanted}")
        if wanted in scalars:
            section = {"label": wanted, "value": scalars[wanted]}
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


def _load_square(path: Path) -> list[list[float]]:
    rows = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        rows.append([float(token.replace("D", "E").replace("d", "e")) for token in line.split()])
    width = len(rows)
    if width == 0 or any(len(row) != width for row in rows):
        # Lower triangle: one row of growing length, or one flat stream.
        flat = [value for row in rows for value in row]
        size = int(round((len(flat) * 2) ** 0.5))
        if size * (size + 1) // 2 != len(flat):
            raise ToolError("matrix is not square and is not a lower triangle")
        matrix = [[0.0] * size for _ in range(size)]
        cursor = 0
        for i in range(size):
            for j in range(i + 1):
                matrix[i][j] = flat[cursor]
                matrix[j][i] = flat[cursor]
                cursor += 1
        return matrix
    return rows


def _matmul(left: list[list[float]], right: list[list[float]]) -> list[list[float]]:
    size = len(left)
    return [
        [sum(left[i][k] * right[k][j] for k in range(size)) for j in range(size)]
        for i in range(size)
    ]


def _blocks(sizes: list[int]) -> list[tuple[int, int]]:
    blocks = []
    cursor = 0
    for size in sizes:
        blocks.append((cursor, cursor + size))
        cursor += size
    return blocks


def mayer_bond_order(arguments: dict) -> dict:
    alpha = _load_square(Path(arguments["alpha"]))
    overlap = _load_square(Path(arguments["overlap"]))
    size = len(alpha)
    if len(overlap) != size:
        raise ToolError("density and overlap dimensions differ")
    if arguments.get("beta"):
        beta = _load_square(Path(arguments["beta"]))
        if len(beta) != size:
            raise ToolError("beta density dimension differs")
        if abs(alpha[0][0] - 2.0 * beta[0][0]) < 0.0001:
            alpha = [[value * 0.5 for value in row] for row in alpha]
    else:
        beta = [[0.0] * size for _ in range(size)]
    blocks = _blocks([int(value) for value in arguments["blocks"]])
    if blocks[-1][1] != size:
        raise ToolError("basis-function blocks do not cover the matrix")
    pa = _matmul(alpha, overlap)
    pb = _matmul(beta, overlap)
    bonds = []
    for i, (a0, a1) in enumerate(blocks):
        for j in range(i + 1, len(blocks)):
            b0, b1 = blocks[j]
            total = 0.0
            for mu in range(a0, a1):
                for nu in range(b0, b1):
                    total += pa[mu][nu] * pa[nu][mu]
                    total += pb[mu][nu] * pb[nu][mu]
            order = 2.0 * total
            if order >= 1.0e-8:
                bonds.append({"atom1": i + 1, "atom2": j + 1, "mayer": order})
    output = arguments.get("output")
    if output:
        lines = [f"{bond['atom1']:5d} {bond['atom2']:5d} {bond['mayer']:14.8f}" for bond in bonds]
        Path(output).write_text("\n".join(lines) + ("\n" if lines else ""))
    return ok({"bonds": bonds, "output": output, "natoms": len(blocks), "nbasis": size})


def charge_transfer_numbers(arguments: dict) -> dict:
    matrix = _load_square(Path(arguments["path"]))
    blocks = _blocks([int(value) for value in arguments["blocks"]])
    if blocks[-1][1] != len(matrix):
        raise ToolError("basis-function blocks do not cover the transition density")
    mode = arguments.get("mode", "square")
    if mode not in ("square", "absolute", "rms", "diagonal"):
        raise ToolError("mode must be square, absolute, rms, or diagonal")
    reduced = []
    for block_index, (a0, a1) in enumerate(blocks):
        row = []
        for other_index, (b0, b1) in enumerate(blocks):
            if mode == "diagonal" and block_index == other_index:
                total = 0.0
                for offset in range(a1 - a0):
                    total += abs(matrix[a0 + offset][b0 + offset])
            else:
                total = 0.0
                for mu in range(a0, a1):
                    for nu in range(b0, b1):
                        value = matrix[mu][nu]
                        total += abs(value) if mode == "absolute" else value * value
                if mode == "rms" or (mode == "diagonal" and block_index != other_index):
                    total = math.sqrt(total)
            row.append(total)
        reduced.append(row)
    output = arguments.get("output")
    if output:
        body = [" ".join(f"{value:14.8f}" for value in row) for row in reduced]
        Path(output).write_text("\n".join(body) + "\n")
    flat = [value for row in reduced for value in row]
    return ok(
        {
            "mode": mode,
            "natoms": len(blocks),
            "sum": sum(flat),
            "matrix": reduced,
            "output": output,
        }
    )


def _jacobi_sqrt(matrix: list[list[float]]) -> list[list[float]]:
    size = len(matrix)
    work = [row[:] for row in matrix]
    vectors = [[1.0 if i == j else 0.0 for j in range(size)] for i in range(size)]
    for _ in range(64):
        pivot = 0.0
        pi = pj = 0
        for i in range(size):
            for j in range(i + 1, size):
                if abs(work[i][j]) > pivot:
                    pivot = abs(work[i][j])
                    pi, pj = i, j
        if pivot < 1.0e-15:
            break
        app = work[pi][pi]
        aqq = work[pj][pj]
        apq = work[pi][pj]
        tau = (aqq - app) / (2.0 * apq)
        tangent = math.copysign(1.0, tau) / (abs(tau) + math.sqrt(1.0 + tau * tau))
        cosine = 1.0 / math.sqrt(1.0 + tangent * tangent)
        sine = tangent * cosine
        for k in range(size):
            if k not in (pi, pj):
                aik = work[k][pi]
                ajk = work[k][pj]
                work[k][pi] = work[pi][k] = cosine * aik - sine * ajk
                work[k][pj] = work[pj][k] = sine * aik + cosine * ajk
        work[pi][pi] = cosine * cosine * app - 2.0 * sine * cosine * apq + sine * sine * aqq
        work[pj][pj] = sine * sine * app + 2.0 * sine * cosine * apq + cosine * cosine * aqq
        work[pi][pj] = work[pj][pi] = 0.0
        for k in range(size):
            vpi = vectors[k][pi]
            vpj = vectors[k][pj]
            vectors[k][pi] = cosine * vpi - sine * vpj
            vectors[k][pj] = sine * vpi + cosine * vpj
    weights = []
    for index in range(size):
        if work[index][index] < 0.0:
            raise ToolError("overlap eigenvalue is negative")
        weights.append(math.sqrt(work[index][index]))
    scaled = [[vectors[i][k] * weights[k] for k in range(size)] for i in range(size)]
    return _matmul(scaled, [[vectors[j][i] for j in range(size)] for i in range(size)])


def wiberg_bond_order(arguments: dict) -> dict:
    alpha = _load_square(Path(arguments["alpha"]))
    overlap = _load_square(Path(arguments["overlap"]))
    size = len(alpha)
    if arguments.get("beta"):
        beta = _load_square(Path(arguments["beta"]))
        if abs(alpha[0][0] - 2.0 * beta[0][0]) < 0.0001:
            alpha = [[value * 0.5 for value in row] for row in alpha]
    else:
        beta = [[0.0] * size for _ in range(size)]
    root = _jacobi_sqrt(overlap)
    transformed_alpha = _matmul(root, _matmul(alpha, root))
    transformed_beta = _matmul(root, _matmul(beta, root))
    arguments = dict(arguments)
    arguments["alpha_matrix"] = transformed_alpha
    arguments["beta_matrix"] = transformed_beta
    return _bond_pairs(arguments, transformed_alpha, transformed_beta, "wiberg")


def mulliken_bond_order(arguments: dict) -> dict:
    alpha = _load_square(Path(arguments["alpha"]))
    overlap = _load_square(Path(arguments["overlap"]))
    size = len(alpha)
    if arguments.get("beta"):
        beta = _load_square(Path(arguments["beta"]))
    else:
        beta = [[0.0] * size for _ in range(size)]
    blocks = _blocks([int(value) for value in arguments["blocks"]])
    bonds = []
    for i, (a0, a1) in enumerate(blocks):
        for j in range(i + 1, len(blocks)):
            b0, b1 = blocks[j]
            total = 0.0
            for mu in range(a0, a1):
                for nu in range(b0, b1):
                    total += alpha[mu][nu] * overlap[mu][nu]
                    total += beta[mu][nu] * overlap[mu][nu]
            order = 2.0 * total
            if order >= 1.0e-8:
                bonds.append({"atom1": i + 1, "atom2": j + 1, "mulliken": order})
    return ok({"bonds": bonds, "natoms": len(blocks), "nbasis": size})


def _bond_pairs(arguments: dict, alpha: list[list[float]], beta: list[list[float]], key: str) -> dict:
    blocks = _blocks([int(value) for value in arguments["blocks"]])
    if blocks[-1][1] != len(alpha):
        raise ToolError("basis-function blocks do not cover the matrix")
    bonds = []
    for i, (a0, a1) in enumerate(blocks):
        for j in range(i + 1, len(blocks)):
            b0, b1 = blocks[j]
            total = 0.0
            for mu in range(a0, a1):
                for nu in range(b0, b1):
                    total += alpha[mu][nu] * alpha[nu][mu]
                    total += beta[mu][nu] * beta[nu][mu]
            order = 2.0 * total
            if order >= 1.0e-8:
                bonds.append({"atom1": i + 1, "atom2": j + 1, key: order})
    return ok({"bonds": bonds, "natoms": len(blocks), "nbasis": len(alpha)})


def _fchk_array(path: Path, label: str) -> list[float]:
    lines = path.read_text(errors="replace").splitlines()
    for index, line in enumerate(lines):
        match = re.match(r"^(.*?)\s+[IR]\s+N=\s*(\d+)\s*$", line.strip())
        if not match:
            continue
        name = re.sub(r"\s+", " ", match.group(1).strip()).lower()
        if name != label.lower():
            continue
        count = int(match.group(2))
        values: list[float] = []
        cursor = index + 1
        while len(values) < count and cursor < len(lines):
            values.extend(float(token.replace("D", "E").replace("d", "e")) for token in lines[cursor].split())
            cursor += 1
        if len(values) < count:
            raise ToolError(f"fchk section {label} ended early")
        return values[:count]
    raise ToolError(f"fchk section not found: {label}")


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
    return wfx_cube(
        arguments["path"],
        arguments["output"],
        arguments["job"],
        int(arguments.get("quality", 2)),
        int(arguments.get("orbital", 1)),
        arguments.get("method", "SCF"),
    )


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
    else:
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
        "Contract a transition-density matrix into atom blocks by sum of squares or sum of absolute values.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "blocks": {"type": "array", "items": {"type": "integer"}},
                "mode": {"type": "string", "enum": ["square", "absolute", "rms", "diagonal"]},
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
        "Write Current cartesian coordinates from an fchk file to xyz, converting bohr to angstrom with 0.52917720859.",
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
        "Evaluate a wfx file on a grid. Jobs: orbital, density, gradient-norm, laplacian, hole-particle, transition.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "output": {"type": "string"},
                "job": {"type": "string"},
                "quality": {"type": "integer"},
                "orbital": {"type": "integer"},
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
                "source": {"type": "string"},
                "overlap": {"type": "string"},
                "x_plus_y": {"type": "string"},
                "x_minus_y": {"type": "string"},
                "nfc": {"type": "integer"},
                "nfv": {"type": "integer"},
                "noa": {"type": "integer"},
                "nva": {"type": "integer"},
                "nstates": {"type": "integer"},
            },
            "required": ["path", "output"],
        },
        natural_transition_orbitals,
    )


_register()
