"""Cube arithmetic, unit conversion, and reduced density gradient."""

from __future__ import annotations

from gpview_agent.cubeio import (
    BOHR_TO_ANGSTROM,
    Cube,
    read_cube,
    same_grid,
    scale_geometry,
    stats,
    write_cube,
)
from gpview_agent.registry import ToolError, ok, registry

RDG_FACTOR = 0.16162045967399552


def _require_same(left: Cube, right: Cube) -> None:
    if not same_grid(left, right):
        raise ToolError("cube grids differ in atom count, origin, or axis vectors")


def cube_info(arguments: dict) -> dict:
    cube = read_cube(arguments["path"])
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
    source = read_cube(arguments["path"])
    output = arguments["output"]
    if operation == "square":
        result = Cube(source.comments, source.natoms, source.origin, source.axes, source.atoms, [value * value for value in source.values])
    elif operation == "scale":
        factor = float(arguments["factor"])
        result = Cube(source.comments, source.natoms, source.origin, source.axes, source.atoms, [value * factor for value in source.values])
    elif operation in ("add", "subtract"):
        other = read_cube(arguments["other"])
        _require_same(source, other)
        if operation == "add":
            values = [left + right for left, right in zip(source.values, other.values)]
        else:
            values = [left - right for left, right in zip(source.values, other.values)]
        result = Cube(source.comments, source.natoms, source.origin, source.axes, source.atoms, values)
    elif operation == "bohr_to_angstrom":
        result = scale_geometry(source, BOHR_TO_ANGSTROM)
    elif operation == "angstrom_to_bohr":
        result = scale_geometry(source, 1.0 / BOHR_TO_ANGSTROM)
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


def _register() -> None:
    registry.register(
        "cube_info",
        "cube",
        "Read one scalar Gaussian cube and report its grid and value range.",
        {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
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
                "path": {"type": "string"},
                "other": {"type": "string"},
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


_register()
