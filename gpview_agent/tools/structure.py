"""Structure, trajectory, and file-classification tools."""

from __future__ import annotations

import math
import re
from pathlib import Path

from gpview_agent.registry import ToolError, ok, registry

_ELEMENT_SYMBOLS = (
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca "
    "Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr "
    "Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba "
    "La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta "
    "W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa "
    "U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt "
    "Ds Rg Cn Nh Fl Mc Lv Ts Og"
).split()
SYMBOLS = {symbol.upper(): number for number, symbol in enumerate(_ELEMENT_SYMBOLS, start=1)}
BY_NUMBER = {number: symbol for number, symbol in enumerate(_ELEMENT_SYMBOLS, start=1)}


def classify(path: Path) -> str:
    suffix = path.suffix.lower()
    names = {
        ".gjf": "gaussian-input",
        ".com": "gaussian-input",
        ".log": "gaussian-log",
        ".out": "gaussian-log",
        ".fchk": "gaussian-fchk",
        ".fch": "gaussian-fchk",
        ".wfx": "gaussian-wfx",
        ".cub": "cube",
        ".cube": "cube",
        ".xyz": "xyz",
        ".pdb": "pdb",
        ".inp": "gamess-input",
        ".gukin": "gamess-input",
        ".mop": "mopac-input",
        ".mopcrt": "mopac-input",
        ".mpc": "mopac-input",
        ".mp": "mopro-input",
        ".nw": "nwchem-input",
        ".qcin": "qchem-input",
    }
    if path.is_dir():
        return "directory"
    if path.name.lower().endswith("rwfdump") or "rwf" in path.name.lower():
        return "gaussian-rwf-dump"
    return names.get(suffix, "text")


def _xyz_frames(text: str) -> list[list[tuple[str, float, float, float]]]:
    frames: list[list[tuple[str, float, float, float]]] = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        if not lines[index].strip():
            index += 1
            continue
        frame_number = len(frames) + 1
        try:
            count = int(lines[index].strip())
        except ValueError as exc:
            raise ToolError(f"xyz frame {frame_number} has an invalid atom count") from exc
        if count <= 0:
            raise ToolError(f"xyz frame {frame_number} must have a positive atom count")
        if index + 2 + count > len(lines):
            raise ToolError(f"xyz frame {frame_number} ended early")
        # The comment line is required, but may be empty. Do not discard it.
        index += 2
        atoms = []
        for atom_number in range(1, count + 1):
            parts = lines[index].split()
            if len(parts) < 4:
                raise ToolError(f"xyz frame {frame_number}, atom {atom_number} needs three coordinates")
            try:
                coordinates = tuple(float(value.replace("D", "E").replace("d", "e")) for value in parts[1:4])
            except ValueError as exc:
                raise ToolError(f"xyz frame {frame_number}, atom {atom_number} has an invalid coordinate") from exc
            if not all(math.isfinite(value) for value in coordinates):
                raise ToolError(f"xyz frame {frame_number}, atom {atom_number} has a non-finite coordinate")
            atoms.append((parts[0], *coordinates))
            index += 1
        frames.append(atoms)
    if not frames:
        raise ToolError("no xyz frames")
    return frames


def _gjf_atoms(text: str) -> list[tuple[str, float, float, float]]:
    from gpview.constants import BOHR_TO_ANGSTROM
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        parts = line.split()
        if len(parts) == 2:
            try:
                int(parts[0])
                int(parts[1])
                start = index + 1
                break
            except ValueError:
                continue
    if start is None:
        raise ToolError("gaussian input has no charge and multiplicity line")
    atoms = []
    scale = BOHR_TO_ANGSTROM if re.search(r'\bunits\s*=\s*(?:au|bohr)\b', text, re.I) else 1.0
    for line in lines[start:]:
        if not line.strip():
            break
        parts = line.split()
        if len(parts) < 4:
            break
        coordinates = parts[2:5] if len(parts) == 5 and parts[1] in ('0','-1') else parts[1:4]
        values = [float(v.replace('D','E').replace('d','e'))*scale for v in coordinates]
        if not all(math.isfinite(v) for v in values):
            raise ToolError('Gaussian Cartesian coordinates must be finite')
        atoms.append((parts[0], *values))
    if not atoms:
        raise ToolError("gaussian input has no coordinates")
    return atoms


def _pdb_atoms(text: str) -> list[tuple[str, float, float, float]]:
    atoms = []
    for line in text.splitlines():
        if line.startswith(("ATOM", "HETATM")) and len(line) >= 54:
            symbol = line[76:78].strip() if len(line) >= 78 else ""
            if not symbol:
                symbol = "".join(char for char in line[12:16] if char.isalpha())[:2]
            atoms.append((symbol, float(line[30:38]), float(line[38:46]), float(line[46:54])))
    if not atoms:
        raise ToolError("pdb file has no ATOM records")
    return atoms


def _log_atoms(text: str) -> list[tuple[str, float, float, float]]:
    lines = text.splitlines()
    for marker in ("Standard orientation:", "Input orientation:"):
        if marker not in text:
            continue
        start = next(index for index, line in enumerate(lines) if marker in line)
        rows = []
        for line in lines[start + 5 :]:
            if "---" in line:
                if rows:
                    break
                continue
            parts = line.split()
            if len(parts) < 6:
                continue
            try:
                rows.append((BY_NUMBER.get(int(parts[1]), parts[1]), float(parts[3]), float(parts[4]), float(parts[5])))
            except ValueError:
                continue
        if rows:
            return rows
    raise ToolError("gaussian log has no orientation block")


def read_atoms(path: Path) -> list[tuple[str, float, float, float]]:
    kind = classify(path)
    text = path.read_text(errors="replace")
    if kind == "xyz":
        return _xyz_frames(text)[0]
    if kind == "gaussian-input":
        return _gjf_atoms(text)
    if kind == "pdb":
        return _pdb_atoms(text)
    if kind == "gaussian-log":
        return _log_atoms(text)
    raise ToolError(f"cannot read coordinates from {kind}")


def _atom_payload(atoms: list[tuple[str, float, float, float]]) -> dict:
    return {
        "natoms": len(atoms),
        "atoms": [
            {"index": index + 1, "symbol": symbol, "x": x, "y": y, "z": z}
            for index, (symbol, x, y, z) in enumerate(atoms)
        ],
    }


def classify_file(arguments: dict) -> dict:
    path = Path(arguments["path"])
    if not path.exists():
        raise ToolError(f"missing file {path}")
    return ok({"path": str(path), "kind": classify(path)})


def read_structure(arguments: dict) -> dict:
    path = Path(arguments["path"])
    payload = _atom_payload(read_atoms(path))
    payload["path"] = str(path)
    payload["kind"] = classify(path)
    return ok(payload)


def trajectory_report(arguments: dict) -> dict:
    path = Path(arguments["path"])
    frames = _xyz_frames(path.read_text(errors="replace"))
    counts = {len(frame) for frame in frames}
    if len(counts) != 1:
        raise ToolError("xyz frames have different atom counts")
    if any([a[0].upper() for a in frame] != [a[0].upper() for a in frames[0]] for frame in frames[1:]):
        raise ToolError('xyz frames have different atom identities or ordering')
    report = {
        "path": str(path),
        "frames": len(frames),
        "natoms": len(frames[0]),
    }
    if "atom1" in arguments and "atom2" in arguments:
        left = int(arguments["atom1"]) - 1
        right = int(arguments["atom2"]) - 1
        if min(left, right) < 0 or max(left, right) >= len(frames[0]):
            raise ToolError("atom index is outside the frame")
        distances = []
        for frame in frames:
            one = frame[left]
            two = frame[right]
            distances.append(math.dist((one[1], one[2], one[3]), (two[1], two[2], two[3])))
        report["bond"] = {
            "atom1": left + 1,
            "atom2": right + 1,
            "first": distances[0],
            "last": distances[-1],
            "minimum": min(distances),
            "maximum": max(distances),
        }
        output = arguments.get("output")
        if output:
            lines = [f"{index + 1:8d} {distance:16.8f}" for index, distance in enumerate(distances)]
            Path(output).write_text("\n".join(lines) + "\n")
            report["output"] = output
    return ok(report)


def measure_structure(arguments: dict) -> dict:
    """Measure ordered atoms with the same NumPy kernel used by the Qt inspector."""
    from gpview.measurements import measure
    from gpview.constants import BOHR_TO_ANGSTROM
    from gpview_agent.tools.molecule import load_atoms, _symbol
    from gpview_agent.cubeio import read_cube
    import re

    path = Path(arguments['path'])
    indices = arguments.get('atoms')
    if (not isinstance(indices, list) or not 1 <= len(indices) <= 4 or
            any(type(i) is not int or i < 1 for i in indices) or len(set(indices)) != len(indices)):
        raise ToolError('Select one to four distinct one-based atom indices in measurement order')
    number = arguments.get('frame', 1)
    if type(number) is not int or number < 1:
        raise ToolError('Frame index must be a positive one-based integer')
    kind = classify(path)
    if kind == 'xyz':
        frames = _xyz_frames(path.read_text(errors='replace'))
        if number > len(frames):
            raise ToolError(f'Frame must be between 1 and {len(frames)}')
        atoms = [(_symbol(a[0]), *a[1:]) for a in frames[number-1]]
    elif number != 1:
        raise ToolError('Frame selection is supported for XYZ trajectories')
    elif kind == 'cube':
        cube = read_cube(path)
        scale = BOHR_TO_ANGSTROM if cube.units == 'bohr' else 1.0
        atoms = [(BY_NUMBER[int(a[0])], *(float(v)*scale for v in a[2:])) for a in cube.atoms]
    elif kind == 'gaussian-wfx':
        text = path.read_text()
        def values(tag):
            match = re.search(rf'<{tag}>\s*(.*?)\s*</{tag}>', text, re.S | re.I)
            if not match:
                raise ToolError(f'Missing WFX section: {tag}')
            return match[1].replace('D','E').replace('d','e').split()
        numbers = [int(v) for v in values('Atomic Numbers')]
        coordinates = [float(v)*BOHR_TO_ANGSTROM for v in values('Nuclear Cartesian Coordinates')]
        if len(coordinates) != len(numbers)*3:
            raise ToolError('WFX coordinate and atom counts differ')
        atoms = [(BY_NUMBER[z], *coordinates[3*i:3*i+3]) for i,z in enumerate(numbers)]
    else:
        atoms = load_atoms(path)
    if max(indices) > len(atoms):
        raise ToolError(f'Atom index is outside the structure (1–{len(atoms)})')
    selected = [atoms[i-1] for i in indices]
    return ok({'path': str(path), 'frame': number, 'indices': indices,
               'labels': [f'{a[0]}{i}' for i,a in zip(indices, selected)],
               'measurements': measure([a[1:] for a in selected]),
               'units': {'distance': 'angstrom', 'angle': 'degree', 'dihedral': 'degree'}})


def _register() -> None:
    registry.register('measure_structure', 'structure',
        'Measure ordered atoms in XYZ, FCHK, WFX, cube, PDB, Gaussian input or log geometry. One-based indices; distance in angstrom, angle and signed dihedral in degrees. Uses the desktop measurement kernel.',
        {'type': 'object', 'properties': {'path': {'type': 'string'},
            'atoms': {'type': 'array', 'items': {'type': 'integer', 'minimum': 1}, 'minItems': 1, 'maxItems': 4},
            'frame': {'type': 'integer', 'minimum': 1}}, 'required': ['path','atoms']}, measure_structure)
    registry.register(
        "classify_file",
        "orchestrator",
        "Identify a GPView input and name the analysis family it belongs to.",
        {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
        classify_file,
    )
    registry.register(
        "read_structure",
        "structure",
        "Read atoms and Cartesian coordinates from xyz, gjf, pdb, or a Gaussian log orientation block.",
        {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
        read_structure,
    )
    registry.register(
        "trajectory_report",
        "animation",
        "Count xyz frames and, when two atom indices are given, report the bond-length series.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "atom1": {"type": "integer"},
                "atom2": {"type": "integer"},
                "output": {"type": "string"},
            },
            "required": ["path"],
        },
        trajectory_report,
    )


_register()
