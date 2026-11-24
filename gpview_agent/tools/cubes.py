"""Cube arithmetic, unit conversion, and reduced density gradient."""

from __future__ import annotations

from pathlib import Path

from gpview_agent.cubeio import (
    BOHR_TO_ANGSTROM,
    Cube,
    convert_units,
    number,
    read_cube,
    same_grid,
    stats,
    write_cube,
)
from gpview_agent.marching import triangles
from gpview_agent.registry import ToolError, ok, registry

RDG_FACTOR = 0.16162045967399552


def _require_same(left: Cube, right: Cube) -> None:
    if not same_grid(left, right):
        raise ToolError("cube grids differ in atom count, origin, or axis vectors")


def cube_info(arguments: dict) -> dict:
    cube = read_cube(arguments["path"], field=arguments.get("field", 1))
    nx, ny, nz = cube.counts
    return ok(
        {
            "path": arguments["path"],
            "natoms": cube.natoms,
            "counts": [nx, ny, nz],
            "origin": cube.origin,
            "axes": [{"count": count, "vector": vector} for count, vector in cube.axes],
            **stats(cube.values),
        }
    )


def cube_transform(arguments: dict) -> dict:
    operation = arguments["operation"]
    source = read_cube(arguments["path"], field=arguments.get("field", 1))
    output = arguments["output"]
    if operation == "square":
        result = Cube(source.comments, source.natoms, source.origin, source.axes, source.atoms, [value * value for value in source.values])
    elif operation == "scale":
        factor = number(str(arguments["factor"]))
        result = Cube(source.comments, source.natoms, source.origin, source.axes, source.atoms, [value * factor for value in source.values])
    elif operation in ("add", "subtract"):
        other = read_cube(arguments["other"], field=arguments.get("other_field", 1))
        _require_same(source, other)
        if operation == "add":
            values = [left + right for left, right in zip(source.values, other.values)]
        else:
            values = [left - right for left, right in zip(source.values, other.values)]
        result = Cube(source.comments, source.natoms, source.origin, source.axes, source.atoms, values)
    elif operation == "bohr_to_angstrom":
        result = convert_units(source, "angstrom")
    elif operation == "angstrom_to_bohr":
        result = convert_units(source, "bohr")
    else:
        raise ToolError(f"unknown cube operation {operation}")
    result.comments = [f"GPView agent {operation}", source.comments[1]]
    write_cube(output, result)
    return ok({"operation": operation, "output": output, **stats(result.values)})


def cube_rdg(arguments: dict) -> dict:
    gradient = read_cube(arguments["gradient"])
    density = read_cube(arguments["density"])
    _require_same(gradient, density)
    values = []
    for grad, rho in zip(gradient.values, density.values):
        magnitude = abs(rho)
        if magnitude == 0.0:
            raise ToolError("density voxel is zero; reduced density gradient is undefined")
        values.append(RDG_FACTOR * grad / magnitude ** (4.0 / 3.0))
    result = Cube(gradient.comments, gradient.natoms, gradient.origin, gradient.axes, gradient.atoms, values)
    result.comments = ["GPView agent reduced density gradient", gradient.comments[1]]
    write_cube(arguments["output"], result)
    return ok(
        {
            "output": arguments["output"],
            "formula": "0.16162045967399552 * |grad| / |rho|^(4/3)",
            **stats(values),
        }
    )


def _at(values: list[float], counts: tuple[int, int, int], ix: int, iy: int, iz: int) -> float:
    nx, ny, nz = counts
    return values[((ix * ny) + iy) * nz + iz]


def _color(value: float, low: float, high: float) -> str:
    span = high - low
    tone = 0.5 if span == 0 else max(0.0, min(1.0, (value - low) / span))
    red = int(255 * tone)
    blue = int(255 * (1.0 - tone))
    green = int(180 * (1.0 - abs(2.0 * tone - 1.0)))
    return f"#{red:02x}{green:02x}{blue:02x}"


def cube_slice(arguments: dict) -> dict:
    cube = read_cube(arguments["path"], field=arguments.get("field", 1))
    nx, ny, nz = cube.counts
    plane = arguments.get("plane", "xy")
    if plane == "xy":
        count = nz
        width, height = nx, ny
    elif plane == "xz":
        count = ny
        width, height = nx, nz
    elif plane == "yz":
        count = nx
        width, height = ny, nz
    else:
        raise ToolError("plane must be xy, xz, or yz")
    index = int(arguments["index"]) if arguments.get("index") is not None else count // 2
    if not 0 <= index < count:
        raise ToolError(f"slice index {index} is outside 0..{count - 1}")
    rows = []
    seen = []
    step_u = max(1, width // 80)
    step_v = max(1, height // 80)
    for v in range(0, height, step_v):
        row = []
        for u in range(0, width, step_u):
            if plane == "xy":
                value = _at(cube.values, cube.counts, u, v, index)
            elif plane == "xz":
                value = _at(cube.values, cube.counts, u, index, v)
            else:
                value = _at(cube.values, cube.counts, index, u, v)
            row.append(value)
            seen.append(value)
        rows.append(row)
    low, high = min(seen), max(seen)
    cell = 8
    shapes = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{len(rows[0]) * cell}" height="{len(rows) * cell}">'
    ]
    for y, row in enumerate(rows):
        for x, value in enumerate(row):
            shapes.append(
                f'<rect x="{x * cell}" y="{y * cell}" width="{cell}" height="{cell}" fill="{_color(value, low, high)}"/>'
            )
    shapes.append("</svg>")
    output = Path(arguments["output"]) if arguments.get("output") else Path(arguments["path"]).with_suffix(".svg")
    output.write_text("\n".join(shapes) + "\n")
    return ok(
        {
            "output": str(output),
            "plane": plane,
            "index": index,
            "minimum": low,
            "maximum": high,
            "note": "SVG heatmap of one grid plane. Red is high and blue is low. This is not a 3D isosurface.",
        }
    )


def _coarsen(values: list[float], counts: tuple[int, int, int], origin: list[float], axes: list[list[float]]):
    nx, ny, nz = counts
    limit = 28
    if max(counts) <= limit:
        return values, counts, origin, axes
    stride = max(1, max(nx, ny, nz) // limit)
    new_counts = tuple(max(2, (count - 1) // stride + 1) for count in counts)
    coarse = []
    for i in range(new_counts[0]):
        for j in range(new_counts[1]):
            for k in range(new_counts[2]):
                coarse.append(values[((min(i * stride, nx - 1) * ny) + min(j * stride, ny - 1)) * nz + min(k * stride, nz - 1)])
    scaled = [[component * stride for component in vector] for vector in axes]
    return coarse, new_counts, origin, scaled


def view_isosurface(arguments: dict) -> dict:
    """Browser page with the cube's atoms and a marching-cubes isosurface."""
    from gpview_agent.tools.molecule import _bonds, _page, _payload
    from gpview_agent.tools.structure import BY_NUMBER

    cube = read_cube(arguments["path"], field=arguments.get("field", 1))
    atoms = []
    unit = BOHR_TO_ANGSTROM if cube.units == "bohr" else 1.0
    for atom in cube.atoms:
        atomic_number = int(float(atom[0]))
        coords = [number(token) * unit for token in atom[2:]]
        atoms.append((BY_NUMBER.get(atomic_number, "X"), coords[0], coords[1], coords[2]))
    if not atoms:
        raise ToolError("cube has no atoms to draw")
    origin = [value * unit for value in cube.origin]
    axes = [[component * unit for component in vector] for _count, vector in cube.axes]
    values, counts, origin, axes = _coarsen(cube.values, cube.counts, origin, axes)
    peak = max((abs(value) for value in values), default=0.0)
    surfaces = []
    for fraction in (0.02, 0.05, 0.1, 0.2, 0.35, 0.5):
        level = peak * fraction
        if level == 0.0:
            continue
        positive = triangles(values, counts, origin, axes, level)
        negative = triangles([-value for value in values], counts, origin, axes, level)
        if not positive and not negative:
            continue
        surfaces.append(
            {
                "level": level,
                "positive": [coord for face in positive for coord in face],
                "negative": [coord for face in negative for coord in face],
            }
        )
    title = Path(arguments["path"]).stem
    payload = _payload(title, atoms, _bonds(atoms))
    payload["surfaces"] = surfaces
    payload["level"] = surfaces[min(2, len(surfaces) - 1)]["level"] if surfaces else 0.0
    output = Path(arguments["output"]) if arguments.get("output") else Path(arguments["path"]).with_suffix(".html")
    output.write_text(_page(title, payload))
    return ok(
        {
            "output": str(output),
            "natoms": len(atoms),
            "levels": [item["level"] for item in surfaces],
            "triangles": sum(len(item["positive"]) + len(item["negative"]) for item in surfaces) // 9,
            "note": "Open this HTML file in a browser. The level slider changes the isosurface. Blue is positive and red is negative. A slice is still available with cube_slice.",
        }
    )


def _register() -> None:
    registry.register(
        "cube_info",
        "cube",
        "Read one scalar Gaussian cube and report its grid and value range.",
        {"type": "object", "properties": {"path": {"type": "string"}, "field": {"type": "integer", "minimum": 1}}, "required": ["path"]},
        cube_info,
    )
    registry.register(
        "cube_transform",
        "cube",
        "Square, scale, add, subtract, or convert bohr and angstrom on one scalar cube. Add and subtract need other. Scale needs factor.",
        {
            "type": "object",
            "properties": {
                "operation": {
                    "type": "string",
                    "enum": ["square", "scale", "add", "subtract", "bohr_to_angstrom", "angstrom_to_bohr"],
                },
                "path": {"type": "string"}, "field": {"type": "integer", "minimum": 1},
                "other": {"type": "string"}, "other_field": {"type": "integer", "minimum": 1},
                "factor": {"type": "number"},
                "output": {"type": "string"},
            },
            "required": ["operation", "path", "output"],
        },
        cube_transform,
    )
    registry.register(
        "cube_rdg",
        "cube",
        "Write the reduced density gradient from a gradient-norm cube and a density cube. The grids must match.",
        {
            "type": "object",
            "properties": {
                "gradient": {"type": "string"},
                "density": {"type": "string"},
                "output": {"type": "string"},
            },
            "required": ["gradient", "density", "output"],
        },
        cube_rdg,
    )
    registry.register(
        "cube_slice",
        "cube",
        "Draw one plane of a scalar cube as an SVG heatmap for wavefunction visualization.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"}, "field": {"type": "integer", "minimum": 1},
                "output": {"type": "string"},
                "plane": {"type": "string", "enum": ["xy", "xz", "yz"]},
                "index": {"type": "integer"},
            },
            "required": ["path"],
        },
        cube_slice,
    )
    registry.register(
        "view_isosurface",
        "cube",
        "Write a browser page that draws a cube isosurface around the molecule. The page has a level slider.",
        {
            "type": "object",
            "properties": {"path": {"type": "string"}, "field": {"type": "integer", "minimum": 1}, "output": {"type": "string"}},
            "required": ["path"],
        },
        view_isosurface,
    )


_register()
