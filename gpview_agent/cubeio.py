"""Gaussian cube read and write for one scalar field."""

from __future__ import annotations

from pathlib import Path

BOHR_TO_ANGSTROM = 0.52917720859


def number(token: str) -> float:
    return float(token.replace("D", "E").replace("d", "e"))


class Cube:
    def __init__(
        self,
        comments: list[str],
        natoms: int,
        origin: list[float],
        axes: list[tuple[int, list[float]]],
        atoms: list[list[str]],
        values: list[float],
    ):
        self.comments = comments
        self.natoms = natoms
        self.origin = origin
        self.axes = axes
        self.atoms = atoms
        self.values = values

    @property
    def counts(self) -> tuple[int, int, int]:
        return tuple(abs(axis[0]) for axis in self.axes)  # type: ignore[return-value]

    def geometry_key(self) -> tuple:
        return (
            self.natoms,
            tuple(self.origin),
            tuple((count, tuple(vector)) for count, vector in self.axes),
        )


def read_cube(path: str | Path) -> Cube:
    lines = Path(path).read_text().splitlines()
    if len(lines) < 6:
        raise ValueError("incomplete cube header")
    origin_tokens = lines[2].split()
    if len(origin_tokens) not in (4, 5):
        raise ValueError("expected atom count and grid origin")
    natoms_signed = int(origin_tokens[0])
    nval = int(origin_tokens[4]) if len(origin_tokens) == 5 else 1
    if nval != 1:
        raise ValueError("only one scalar field is supported")
    # GPView writes a negative atom count and one orbital-id record after the atoms.
    natoms = abs(natoms_signed)
    origin = [number(token) for token in origin_tokens[1:4]]
    axes: list[tuple[int, list[float]]] = []
    for index in range(3):
        tokens = lines[3 + index].split()
        if len(tokens) != 4 or int(tokens[0]) == 0:
            raise ValueError("invalid grid axis")
        axes.append((int(tokens[0]), [number(token) for token in tokens[1:]]))
    atom_lines = lines[6 : 6 + natoms]
    if len(atom_lines) != natoms:
        raise ValueError("incomplete atom records")
    atoms = []
    for line in atom_lines:
        tokens = line.split()
        if len(tokens) != 5:
            raise ValueError("invalid atom record")
        atoms.append(tokens)
    cursor = 6 + natoms
    if natoms_signed < 0:
        if cursor >= len(lines):
            raise ValueError("incomplete cube header")
        cursor += 1
    values: list[float] = []
    for line in lines[cursor:]:
        values.extend(number(token) for token in line.split())
    expected = abs(axes[0][0]) * abs(axes[1][0]) * abs(axes[2][0])
    if len(values) != expected:
        raise ValueError(f"expected {expected} scalars, found {len(values)}")
    return Cube(lines[:2], natoms, origin, axes, atoms, values)


def write_cube(path: str | Path, cube: Cube) -> None:
    width = abs(cube.axes[2][0])
    chunks = [cube.comments[0], cube.comments[1]]
    chunks.append(
        f"{cube.natoms:5d}{cube.origin[0]:16.8f}{cube.origin[1]:16.8f}{cube.origin[2]:16.8f}"
    )
    for count, vector in cube.axes:
        chunks.append(f"{count:5d}{vector[0]:16.8f}{vector[1]:16.8f}{vector[2]:16.8f}")
    for atom in cube.atoms:
        atomic_number = int(atom[0])
        charge = number(atom[1])
        coords = [number(token) for token in atom[2:]]
        chunks.append(
            f"{atomic_number:5d}{charge:16.8f}{coords[0]:16.8f}{coords[1]:16.8f}{coords[2]:16.8f}"
        )
    row: list[str] = []
    body: list[str] = []
    for index, value in enumerate(cube.values):
        row.append(f"{value:16.8e}")
        if len(row) == 6 or (index + 1) % width == 0:
            body.append("".join(row))
            row = []
    if row:
        body.append("".join(row))
    Path(path).write_text("\n".join(chunks + body) + "\n")


def scale_geometry(cube: Cube, factor: float) -> Cube:
    origin = [value * factor for value in cube.origin]
    axes = [(count, [component * factor for component in vector]) for count, vector in cube.axes]
    atoms = []
    for atom in cube.atoms:
        coords = [number(token) * factor for token in atom[2:]]
        atoms.append([atom[0], atom[1], f"{coords[0]:.8f}", f"{coords[1]:.8f}", f"{coords[2]:.8f}"])
    return Cube(list(cube.comments), cube.natoms, origin, axes, atoms, list(cube.values))


def same_grid(left: Cube, right: Cube) -> bool:
    return left.geometry_key() == right.geometry_key()


def stats(values: list[float]) -> dict[str, float | int]:
    return {
        "voxels": len(values),
        "minimum": min(values) if values else 0.0,
        "maximum": max(values) if values else 0.0,
    }
