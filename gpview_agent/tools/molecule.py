"""Write a browser page with a 2D projection and a rotatable 3D molecule."""

from __future__ import annotations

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
    "CL": 1.02, "BR": 1.20, "I": 1.39, "B": 0.84, "SI": 1.11, "NA": 1.66, "MG": 1.41,
}
COLORS = {
    "H": "#d8d8d8", "C": "#303030", "N": "#3040d0", "O": "#d02020", "F": "#30c060",
    "P": "#d07020", "S": "#d0c020", "CL": "#1fa01f", "BR": "#8b2500", "I": "#9400d3",
}


def _symbol(token: str) -> str:
    text = token.strip()
    if text.isdigit():
        return BY_NUMBER.get(int(text), "X")
    letters = "".join(char for char in text if char.isalpha())
    if not letters:
        return "X"
    if len(letters) > 1 and letters[1].islower():
        return letters[0].upper() + letters[1].lower()
    return letters[0].upper() + (letters[1].lower() if len(letters) > 1 and letters[:2].upper() in RADII else "")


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
    bonds = []
    for left in range(len(atoms)):
        for right in range(left + 1, len(atoms)):
            distance = math.dist(atoms[left][1:], atoms[right][1:])
            limit = (RADII.get(atoms[left][0].upper(), 0.77) + RADII.get(atoms[right][0].upper(), 0.77)) * 1.3
            if 0.4 < distance <= limit:
                bonds.append([left, right])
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


def _page(title: str, payload: dict) -> str:
    data = json.dumps(payload)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
body {{ margin: 0; font-family: sans-serif; background: #111; color: #eee; }}
header {{ display: flex; gap: 12px; align-items: center; padding: 10px 14px; }}
button {{ background: #222; color: #eee; border: 1px solid #555; padding: 6px 12px; }}
button.on {{ background: #eee; color: #111; }}
canvas {{ width: 100vw; height: calc(100vh - 52px); display: block; }}
</style>
</head>
<body>
<header>
<strong id="title"></strong>
<button id="flat" class="on">2D</button>
<button id="solid">3D</button>
<span id="note"></span>
</header>
<canvas id="view"></canvas>
<script>
const molecule = {data};
const canvas = document.getElementById("view");
const ctx = canvas.getContext("2d");
let mode = "2d";
let yaw = 0.6, pitch = 0.4, scale = 1, drag = null;
document.getElementById("title").textContent = molecule.title + "  " + molecule.atoms.length + " atoms";
document.getElementById("note").textContent = "Drag to rotate the 3D view. The 2D view is the best-fit plane.";
function resize() {{
  canvas.width = canvas.clientWidth * devicePixelRatio;
  canvas.height = canvas.clientHeight * devicePixelRatio;
  draw();
}}
function color(symbol) {{ return molecule.colors[symbol] || "#888888"; }}
function radius(symbol) {{ return symbol === "H" ? 0.28 : 0.42; }}
function project3(atom) {{
  const x = atom.x, y = atom.y, z = atom.z;
  const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
  const x1 = cy * x + sy * z;
  const z1 = -sy * x + cy * z;
  const y1 = cp * y - sp * z1;
  const z2 = sp * y + cp * z1;
  return [x1, y1, z2];
}}
function draw() {{
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const points = molecule.atoms.map(atom => mode === "2d" ? [atom.u, atom.v, 0] : project3(atom));
  let max = 1;
  points.forEach(point => {{ max = Math.max(max, Math.abs(point[0]), Math.abs(point[1])); }});
  const fit = Math.min(canvas.width, canvas.height) * 0.38 * scale / max;
  const map = points.map(point => [canvas.width / 2 + point[0] * fit, canvas.height / 2 - point[1] * fit, point[2]]);
  const order = map.map((point, index) => [point[2], index]).sort((a, b) => a[0] - b[0]);
  ctx.lineWidth = Math.max(2, fit * 0.08);
  ctx.strokeStyle = "#9aa";
  molecule.bonds.forEach(bond => {{
    const a = map[bond[0]], b = map[bond[1]];
    ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
  }});
  order.forEach(item => {{
    const atom = molecule.atoms[item[1]];
    const point = map[item[1]];
    ctx.beginPath();
    ctx.fillStyle = color(atom.symbol);
    ctx.arc(point[0], point[1], radius(atom.symbol) * fit, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#fff";
    ctx.font = "14px sans-serif";
    ctx.fillText(atom.symbol, point[0] + 4, point[1] - 4);
  }});
}}
document.getElementById("flat").onclick = () => {{ mode = "2d"; document.getElementById("flat").className = "on"; document.getElementById("solid").className = ""; draw(); }};
document.getElementById("solid").onclick = () => {{ mode = "3d"; document.getElementById("solid").className = "on"; document.getElementById("flat").className = ""; draw(); }};
canvas.onpointerdown = event => {{ drag = [event.clientX, event.clientY]; }};
canvas.onpointerup = () => {{ drag = null; }};
canvas.onpointermove = event => {{
  if (!drag || mode !== "3d") return;
  yaw += (event.clientX - drag[0]) * 0.01;
  pitch += (event.clientY - drag[1]) * 0.01;
  drag = [event.clientX, event.clientY];
  draw();
}};
canvas.onwheel = event => {{ scale *= event.deltaY > 0 ? 0.9 : 1.1; event.preventDefault(); draw(); }};
addEventListener("resize", resize);
resize();
</script>
</body>
</html>
"""


def _payload(title: str, atoms: list[tuple[str, float, float, float]]) -> dict:
    plane = _project(atoms)
    return {
        "title": title,
        "atoms": [
            {"symbol": symbol, "x": x, "y": y, "z": z, "u": plane[index][0], "v": plane[index][1]}
            for index, (symbol, x, y, z) in enumerate(atoms)
        ],
        "bonds": _bonds(atoms),
        "colors": {symbol.title() if len(symbol) == 1 else symbol[0] + symbol[1].lower(): color for symbol, color in COLORS.items()},
    }


def view_molecule(arguments: dict) -> dict:
    path = Path(arguments["path"])
    atoms = load_atoms(path)
    if not atoms:
        raise ToolError("no atoms to draw")
    payload = _payload(path.name, atoms)
    output = Path(arguments["output"]) if arguments.get("output") else path.with_suffix(".html")
    output.write_text(_page(path.name, payload))
    return ok(
        {
            "output": str(output),
            "natoms": len(atoms),
            "nbonds": len(payload["bonds"]),
            "views": ["2d", "3d"],
            "note": "Open this HTML file in a browser. 2D is the best-fit plane. 3D rotates by dragging. Bonds are distance cutoffs, not bond orders.",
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
body {{ margin: 0; font-family: sans-serif; background: #111; color: #eee; }}
main {{ max-width: 40rem; padding: 28px 22px; }}
a {{ color: #9cf; }}
li {{ margin: 10px 0; }}
</style>
</head>
<body>
<main>
<h1>GPView examples</h1>
<p>Each link opens one molecule. Use 2D for the best-fit plane and 3D to rotate.</p>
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
    directory = Path(arguments["output"]) if arguments.get("output") else Path.home() / ".cache" / "gpview" / "examples"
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
            "note": "Open the index link in a browser. Each molecule has 2D and 3D. These links stay up while gpview is running. Bonds are distance cutoffs, not bond orders.",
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
