"""Write a browser page with a 2D projection and a rotatable 3D molecule."""

from __future__ import annotations

import html
import json
import math
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from gpview_agent.cubeio import BOHR_TO_ANGSTROM
from gpview_agent.registry import ToolError, ok, registry
from gpview_agent.tools.structure import BY_NUMBER, classify, read_atoms
from gpview_agent.tools.wavefunction import _fchk_array

RADII = {
    "H": 0.31, "C": 0.76, "N": 0.71, "O": 0.66, "F": 0.57, "P": 1.07, "S": 1.05,
    "CL": 0.99, "BR": 1.14, "I": 1.33, "B": 0.84, "SI": 1.11, "NA": 1.66, "MG": 1.41, "FE": 1.32,
}
# Jmol CPK colors for Z = 1..109, then the same series continued through Og.
# The structure studio's ten element colors replace the Jmol values.
_JMOL = (
    "FFFFFF D9FFFF CC80FF C2FF00 FFB5B5 909090 3050F8 FF0D0D 90E050 B3E3F5 "
    "AB5CF2 8AFF00 BFA6A6 F0C8A0 FF8000 FFFF30 1FF01F 80D1E3 8F40D4 3DFF00 "
    "E6E6E6 BFC2C7 A6A6AB 8A99C7 9C7AC7 E06633 F090A0 50D050 C88033 7D80B0 "
    "C28F8F 668F8F BD80E3 FFA100 A62929 5CB8D1 702EB0 00FF00 94FFFF 94E0E0 "
    "73C2C9 54B5B5 3B9E9E 248F8F 0A7D8C 006985 C0C0C0 FFD98F A67573 668080 "
    "9E63B5 D47A00 940094 429EB0 57178F 00C900 70D4FF FFFFC7 D9FFC7 C7FFC7 "
    "A3FFC7 8FFFC7 61FFC7 45FFC7 30FFC7 1FFFC7 00FF9C 00E675 00D452 00BF38 "
    "00AB24 4DC2FF 4DA6FF 2194D6 267DAB 266696 175487 D0D0E0 FFD123 B8B8D0 "
    "A6544D 575961 9E4FB5 AB5C00 754F45 428296 420066 007D00 70ABFA 00BAFF "
    "00A1FF 008FFF 0080FF 006BFF 545CF2 785CE3 8A4FE3 A136D4 B31FD4 B31FBA "
    "B30DA6 BD0D87 C70066 CC0059 D1004F D90045 E00038 E6002E EB0026 F0001E "
    "F50016 FA000E FF0006 FF1400 FF2800 FF3C00 FF5000 FF6400"
).split()
_STUDIO = {
    "H": "#e6ebec", "C": "#617388", "N": "#4d88f5", "O": "#ef635d", "F": "#91d89b",
    "P": "#e88e40", "S": "#e9be43", "Cl": "#65c76e", "Br": "#b75746", "I": "#9876cc",
}
COLORS = {
    BY_NUMBER[number]: _STUDIO.get(BY_NUMBER[number], f"#{hexcode.lower()}")
    for number, hexcode in enumerate(_JMOL, start=1)
}
VDW = {
    "H": 1.2, "C": 1.7, "N": 1.55, "O": 1.52, "F": 1.47, "P": 1.8, "S": 1.8,
    "CL": 1.75, "BR": 1.85, "I": 1.98, "B": 1.92, "SI": 2.1, "NA": 2.27, "MG": 1.73,
}
_MAX_BONDS = {"H": 1, "F": 1, "CL": 1, "BR": 1, "I": 1, "O": 2, "S": 2, "N": 4, "C": 4, "SI": 4}


_KNOWN = {symbol.upper(): symbol for symbol in BY_NUMBER.values()}


def _symbol(token: str) -> str:
    text = token.strip()
    if text.isdigit():
        return BY_NUMBER.get(int(text), "X")
    letters = "".join(char for char in text if char.isalpha())
    if not letters:
        return "X"
    pair = letters[:2].upper()
    if pair in _KNOWN:
        return _KNOWN[pair]
    return _KNOWN.get(letters[:1].upper(), "X")


def _fchk_atoms(path: Path) -> list[tuple[str, float, float, float]]:
    numbers = [int(value) for value in _fchk_array(path, "Atomic numbers")]
    coordinates = _fchk_array(path, "Current cartesian coordinates")
    atoms = []
    for index, atomic_number in enumerate(numbers):
        atoms.append(
            (
                BY_NUMBER.get(atomic_number, "X"),
                coordinates[3 * index] * BOHR_TO_ANGSTROM,
                coordinates[3 * index + 1] * BOHR_TO_ANGSTROM,
                coordinates[3 * index + 2] * BOHR_TO_ANGSTROM,
            )
        )
    return atoms


def load_atoms(path: Path) -> list[tuple[str, float, float, float]]:
    if classify(path) == "gaussian-fchk":
        return _fchk_atoms(path)
    return [(_symbol(symbol), x, y, z) for symbol, x, y, z in read_atoms(path)]


def _bonds(atoms: list[tuple[str, float, float, float]]) -> list[list[int]]:
    """Distance bonds with an order, using the same cutoffs as the structure studio."""
    candidates = []
    for left in range(len(atoms)):
        for right in range(left + 1, len(atoms)):
            ideal = RADII.get(atoms[left][0].upper(), 0.77) + RADII.get(atoms[right][0].upper(), 0.77)
            distance = math.dist(atoms[left][1:], atoms[right][1:])
            if distance <= 0.4:
                continue
            ratio = distance / ideal
            if ratio < 1.3:
                candidates.append((ratio, left, right))
    candidates.sort()
    degree = [0] * len(atoms)
    bonds = []
    for ratio, left, right in candidates:
        if degree[left] >= _MAX_BONDS.get(atoms[left][0].upper(), 6):
            continue
        if degree[right] >= _MAX_BONDS.get(atoms[right][0].upper(), 6):
            continue
        order = 3 if ratio < 0.78 else 2 if ratio < 0.9 else 1
        bonds.append([left, right, order])
        degree[left] += 1
        degree[right] += 1
    return bonds


def _normalize(vector: list[float]) -> list[float]:
    length = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / length for value in vector]


def _matvec(matrix: list[list[float]], vector: list[float]) -> list[float]:
    return [sum(matrix[row][col] * vector[col] for col in range(3)) for row in range(3)]


def _dominant(matrix: list[list[float]]) -> list[float]:
    vector = [1.0, 0.37, 0.19]
    for _ in range(48):
        vector = _normalize(_matvec(matrix, vector))
    return vector


def _project(atoms: list[tuple[str, float, float, float]]) -> list[list[float]]:
    count = len(atoms)
    center = [sum(atom[axis + 1] for atom in atoms) / count for axis in range(3)]
    shifted = [[atom[axis + 1] - center[axis] for axis in range(3)] for atom in atoms]
    matrix = [[0.0, 0.0, 0.0] for _ in range(3)]
    for point in shifted:
        for row in range(3):
            for col in range(3):
                matrix[row][col] += point[row] * point[col]
    first = _dominant(matrix)
    eigenvalue = sum(first[row] * _matvec(matrix, first)[row] for row in range(3))
    deflated = [
        [matrix[row][col] - eigenvalue * first[row] * first[col] for col in range(3)]
        for row in range(3)
    ]
    second = _dominant(deflated)
    second = _normalize([second[axis] - first[axis] * sum(second[i] * first[i] for i in range(3)) for axis in range(3)])
    return [
        [sum(point[axis] * first[axis] for axis in range(3)), sum(point[axis] * second[axis] for axis in range(3))]
        for point in shifted
    ]


_VIEWER = (Path(__file__).with_name("viewer_template.html")).read_text()


def _page(title: str, payload: dict) -> str:
    data = json.dumps(payload).replace("<", "\\u003c")
    return _VIEWER.replace("__TITLE__", html.escape(title)).replace("__DATA__", data)


_SHELL_COUNT = {0: 1, 1: 3, -1: 4, 2: 6, -2: 6, 3: 10, -3: 10}


def _triangle(values: list[float]) -> list[list[float]] | None:
    size = int(round((-1.0 + (1.0 + 8.0 * len(values)) ** 0.5) / 2.0))
    if size * (size + 1) // 2 != len(values):
        return None
    matrix = [[0.0] * size for _ in range(size)]
    cursor = 0
    for row in range(size):
        for col in range(row + 1):
            matrix[row][col] = matrix[col][row] = values[cursor]
            cursor += 1
    return matrix


def _fchk_mayer(path: Path) -> list[list[int]] | None:
    """Mayer orders from the fchk density and overlap. Distance bonds remain the fallback."""
    try:
        total = _triangle(_fchk_array(path, "Total SCF Density"))
        overlap = _triangle(_fchk_array(path, "Overlap Matrix"))
        shells = [int(value) for value in _fchk_array(path, "Shell types")]
        centers = [int(value) for value in _fchk_array(path, "Shell to atom map")]
    except (ToolError, ValueError):
        return None
    if total is None or overlap is None or len(total) != len(overlap):
        return None
    try:
        beta = _triangle(_fchk_array(path, "Beta SCF Density"))
        alpha = [[total[row][col] - beta[row][col] for col in range(len(total))] for row in range(len(total))]
    except ToolError:
        alpha = total
        beta = [[value * 0.5 for value in row] for row in total]
    if beta is None or len(beta) != len(total):
        return None
    grouped: list[list[int]] = []
    for shell, center in zip(shells, centers):
        count = _SHELL_COUNT.get(shell)
        if count is None:
            return None
        if grouped and grouped[-1][0] == center:
            grouped[-1][1] += count
        else:
            grouped.append([center, count])
    if [item[0] for item in grouped] != list(range(1, len(grouped) + 1)):
        return None
    if sum(item[1] for item in grouped) != len(total):
        return None
    import tempfile

    from gpview_agent.tools.wavefunction import mayer_bond_order

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, matrix in (("alpha", alpha), ("beta", beta), ("overlap", overlap)):
            (root / f"{name}.txt").write_text(
                "\n".join(" ".join(f"{value:.16e}" for value in row) for row in matrix) + "\n"
            )
        result = mayer_bond_order(
            {
                "alpha": str(root / "alpha.txt"),
                "beta": str(root / "beta.txt"),
                "overlap": str(root / "overlap.txt"),
                "blocks": [item[1] for item in grouped],
            }
        )
    drawn = []
    for bond in result["bonds"]:
        order = bond["mayer"]
        if order < 0.2:
            continue
        strands = 3 if order >= 2.5 else 2 if order >= 1.5 else 1
        drawn.append([bond["atom1"] - 1, bond["atom2"] - 1, strands])
    return drawn


def _payload(title: str, atoms: list[tuple[str, float, float, float]], bonds: list[list[int]] | None = None) -> dict:
    plane = _project(atoms)
    return {
        "title": title,
        "atoms": [
            {
                "symbol": symbol,
                "x": x,
                "y": y,
                "z": z,
                "u": plane[index][0],
                "v": plane[index][1],
                "radius": VDW.get(symbol.upper(), 1.7),
            }
            for index, (symbol, x, y, z) in enumerate(atoms)
        ],
        "bonds": _bonds(atoms) if bonds is None else bonds,
        "colors": {symbol.title() if len(symbol) == 1 else symbol[0] + symbol[1].lower(): color for symbol, color in COLORS.items()},
    }


def view_molecule(arguments: dict) -> dict:
    path = Path(arguments["path"])
    atoms = load_atoms(path)
    if not atoms:
        raise ToolError("no atoms to draw")
    title = _title(path) if path.suffix.lower() == ".xyz" else path.stem
    orders = _fchk_mayer(path) if classify(path) == "gaussian-fchk" else None
    payload = _payload(title, atoms, orders)
    from gpview_agent.workspace import place

    output = Path(arguments["output"]) if arguments.get("output") else place(path.with_suffix(".html"))
    output.write_text(_page(title, payload))
    return ok(
        {
            "output": str(output),
            "natoms": len(atoms),
            "nbonds": len(payload["bonds"]),
            "views": ["2d", "3d"],
            "note": "Open this HTML file in a browser. 2D is the best-fit plane, 3D is ball-and-stick, and Space is space-filling. Bond orders are estimated from covalent distances.",
        }
    )


EXAMPLE_ORDER = ("water", "ammonia", "methane", "formaldehyde", "benzene")
_server: ThreadingHTTPServer | None = None
_server_dir: Path | None = None
_server_base: str | None = None


def example_files() -> list[Path]:
    root = Path(__file__).resolve().parent.parent / "examples"
    files = []
    for name in EXAMPLE_ORDER:
        path = root / f"{name}.xyz"
        if not path.is_file():
            raise ToolError(f"missing example {path.name}")
        files.append(path)
    return files


def _title(path: Path) -> str:
    lines = path.read_text().splitlines()
    if len(lines) >= 2 and lines[1].strip():
        return lines[1].strip()
    return path.stem


def _index(items: list[dict]) -> str:
    rows = "\n".join(
        f'<li><a href="{item["file"]}">{item["name"]}</a> · {item["natoms"]} atoms · {item["nbonds"]} bonds</li>'
        for item in items
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>GPView examples</title>
<style>
body {{ margin: 0; font-family: system-ui, sans-serif; background: #18181b; color: #fafafa; }}
main {{ max-width: 40rem; padding: 32px 24px; }}
a {{ color: #fafafa; }}
li {{ margin: 12px 0; }}
p {{ color: #a1a1aa; }}
</style>
</head>
<body>
<main>
<h1>GPView examples</h1>
<p>Each link opens one molecule. 2D is the best-fit plane, 3D rotates, and Space is space-filling.</p>
<ul>
{rows}
</ul>
</main>
</body>
</html>
"""


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return


def stop_example_server() -> None:
    global _server, _server_dir, _server_base
    if _server is not None:
        _server.shutdown()
        _server.server_close()
    _server = None
    _server_dir = None
    _server_base = None


def _serve(directory: Path) -> str:
    global _server, _server_dir, _server_base
    directory = directory.resolve()
    if _server is not None and _server_dir == directory and _server_base:
        return _server_base
    stop_example_server()
    handler = partial(_QuietHandler, directory=str(directory))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, name="gpview-examples", daemon=True).start()
    host, port = server.server_address
    _server = server
    _server_dir = directory
    _server_base = f"http://{host}:{port}"
    return _server_base


def show_examples(arguments: dict) -> dict:
    from gpview_agent.workspace import experiments

    folder = experiments()
    fallback = folder / "examples" if folder is not None else Path.home() / ".cache" / "gpview" / "examples"
    directory = Path(arguments["output"]) if arguments.get("output") else fallback
    directory.mkdir(parents=True, exist_ok=True)
    items = []
    for path in example_files():
        atoms = load_atoms(path)
        if not atoms:
            raise ToolError(f"no atoms in {path.name}")
        title = _title(path)
        payload = _payload(title, atoms)
        page = directory / f"{path.stem}.html"
        page.write_text(_page(title, payload))
        items.append(
            {
                "name": title,
                "file": page.name,
                "natoms": len(atoms),
                "nbonds": len(payload["bonds"]),
            }
        )
    (directory / "index.html").write_text(_index(items))
    base = _serve(directory)
    examples = [
        {
            "name": item["name"],
            "link": f"{base}/{item['file']}",
            "natoms": item["natoms"],
            "nbonds": item["nbonds"],
        }
        for item in items
    ]
    return ok(
        {
            "link": f"{base}/",
            "links": "\n".join(f"{item['name']}: {item['link']}" for item in examples),
            "examples": examples,
            "views": ["2d", "3d"],
            "note": "Open the index link in a browser. 2D is the best-fit plane, 3D is ball-and-stick, and Space is space-filling. These links stay up while gpview is running.",
        }
    )


def _register() -> None:
    registry.register(
        "view_molecule",
        "structure",
        "Write a browser page that shows one molecule in 2D and 3D. Accepts xyz, pdb, gjf, a Gaussian log, or fchk.",
        {
            "type": "object",
            "properties": {"path": {"type": "string"}, "output": {"type": "string"}},
            "required": ["path"],
        },
        view_molecule,
    )
    registry.register(
        "show_examples",
        "structure",
        "Load the built-in example molecules and return browser links for a 2D and 3D view of each. Use when the person asks to see examples and does not give a file.",
        {"type": "object", "properties": {"output": {"type": "string"}}, "required": []},
        show_examples,
    )


_register()
