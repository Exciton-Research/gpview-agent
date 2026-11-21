"""Wavefunction grid evaluation translated from ReadG09wfx.cpp."""

from __future__ import annotations

import math
import re
from pathlib import Path

from gpview_agent.angular import anglp0, anglpdx, anglpdxdx, anglpdy, anglpdydy, anglpdz, anglpdzdz

DRCOE = 1.0
PDRCOE = 9.0
STEPS = {0: 0.9, 1: 0.6, 2: 0.3}


def double_to_int(value: float) -> int:
    """GenFunc.cpp doubletoint: print with default precision, then read a long."""
    rendered = format(value, ".6g")
    whole = rendered.split("e")[0].split("E")[0].split(".")[0]
    if whole in ("", "+", "-"):
        converted = 0
    else:
        converted = int(whole)
    if converted <= value - 0.5:
        converted += 1
    return converted


def _section(text: str, tag: str) -> str:
    match = re.search(rf"<{re.escape(tag)}>\s*(.*?)\s*</{re.escape(tag)}>", text, re.S)
    if not match:
        raise ValueError(f"wfx section missing: {tag}")
    return match.group(1)


def _floats(block: str) -> list[float]:
    return [float(token.replace("D", "E").replace("d", "e")) for token in block.split()]


def _ints(block: str) -> list[int]:
    return [int(token) for token in block.split()]


class Wfx:
    def __init__(self, path: str | Path):
        text = Path(path).read_text(errors="replace")
        self.path = str(path)
        self.atomic_numbers = _ints(_section(text, "Atomic Numbers"))
        self.charges = _floats(_section(text, "Nuclear Charges"))
        self.coordinates = _floats(_section(text, "Nuclear Cartesian Coordinates"))
        self.centers = _ints(_section(text, "Primitive Centers"))
        self.types = _ints(_section(text, "Primitive Types"))
        self.exponents = _floats(_section(text, "Primitive Exponents"))
        self.nprim = len(self.exponents)
        if not (len(self.centers) == len(self.types) == self.nprim):
            raise ValueError("primitive centers, types, and exponents differ in length")
        self.occupations = _optional_floats(text, "Molecular Orbital Occupation Numbers")
        self.energies = _optional_floats(text, "Molecular Orbital Energies")
        self.coefficients = _coefficients(text)
        electrons = _optional_ints(text, "Number of Electrons")
        alpha = _optional_ints(text, "Number of Alpha Electrons")
        beta = _optional_ints(text, "Number of Beta Electrons")
        occupied = _optional_ints(text, "Number of Occupied Molecular Orbitals")
        self.electrons = electrons[0] if electrons else 0
        self.alpha_electrons = alpha[0] if alpha else 0
        self.beta_electrons = beta[0] if beta else 0
        self.occupied = occupied[0] if occupied else 0

    @property
    def natoms(self) -> int:
        return len(self.atomic_numbers)


def _optional_floats(text: str, tag: str) -> list[float]:
    match = re.search(rf"<{re.escape(tag)}>\s*(.*?)\s*</{re.escape(tag)}>", text, re.S)
    return _floats(match.group(1)) if match else []


def _coefficients(text: str) -> list[float]:
    match = re.search(
        r"<Molecular Orbital Primitive Coefficients>\s*(.*?)\s*</Molecular Orbital Primitive Coefficients>",
        text,
        re.S,
    )
    if not match:
        return []
    body = re.sub(r"<MO Number>\s*\d+\s*</MO Number>", " ", match.group(1))
    return _floats(body)


def _optional_ints(text: str, tag: str) -> list[int]:
    match = re.search(rf"<{re.escape(tag)}>\s*(.*?)\s*</{re.escape(tag)}>", text, re.S)
    return _ints(match.group(1)) if match else []


def _local_box(directory: Path) -> list[tuple[float, float, float]] | None:
    path = directory / "local.lpar"
    if not path.exists():
        return None
    rows = []
    for line in path.read_text().splitlines():
        tokens = line.split()
        if len(tokens) >= 3:
            rows.append((float(tokens[0]), float(tokens[1]), float(tokens[2])))
    return rows or None


def grid_geometry(wfx: Wfx, quality: int, directory: Path) -> dict[str, float | int | list[float]]:
    coordinates = wfx.coordinates
    count = wfx.natoms
    cx = sum(coordinates[3 * i] for i in range(count)) / count
    cy = sum(coordinates[3 * i + 1] for i in range(count)) / count
    cz = sum(coordinates[3 * i + 2] for i in range(count)) / count
    xs = [coordinates[3 * (center - 1)] for center in wfx.centers]
    ys = [coordinates[3 * (center - 1) + 1] for center in wfx.centers]
    zs = [coordinates[3 * (center - 1) + 2] for center in wfx.centers]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    zmin, zmax = min(zs), max(zs)
    # The C++ box starts from the nuclear centroid, then primitive centers expand it.
    xmin, xmax = min(xmin, cx), max(xmax, cx)
    ymin, ymax = min(ymin, cy), max(ymax, cy)
    zmin, zmax = min(zmin, cz), max(zmax, cz)
    local = _local_box(directory)
    if local:
        cx = sum(row[0] for row in local) / len(local)
        cy = sum(row[1] for row in local) / len(local)
        cz = sum(row[2] for row in local) / len(local)
        xmin = min(row[0] for row in local)
        xmax = max(row[0] for row in local)
        ymin = min(row[1] for row in local)
        ymax = max(row[1] for row in local)
        zmin = min(row[2] for row in local)
        zmax = max(row[2] for row in local)
        if len(local) == 1:
            xmin = xmax = cx
            ymin = ymax = cy
            zmin = zmax = cz
    step = STEPS.get(quality, 0.3)
    nx = ny = nz = 40
    dx = DRCOE * (xmax - xmin) + PDRCOE
    dy = DRCOE * (ymax - ymin) + PDRCOE
    dz = DRCOE * (zmax - zmin) + PDRCOE
    if dx > step * nx:
        nx = double_to_int(dx / step)
    if dy > step * ny:
        ny = double_to_int(dy / step)
    if dz > step * nz:
        nz = double_to_int(dz / step)
    return {
        "origin": [cx - step * nx / 2.0, cy - step * ny / 2.0, cz - step * nz / 2.0],
        "counts": [nx, ny, nz],
        "step": step,
        "x0": xs,
        "y0": ys,
        "z0": zs,
        "exponent": [-value for value in wfx.exponents],
    }


def _amplitudes(wfx: Wfx, geometry: dict, x: float, y: float, z: float) -> dict[str, list[float]]:
    values = {"value": [], "dx": [], "dy": [], "dz": [], "dxx": [], "dyy": [], "dzz": []}
    for index, shell in enumerate(wfx.types):
        dx = x - geometry["x0"][index]
        dy = y - geometry["y0"][index]
        dz = z - geometry["z0"][index]
        exponent = geometry["exponent"][index]
        gaussian = math.exp(exponent * (dx * dx + dy * dy + dz * dz))
        values["value"].append(anglp0(shell, dx, dy, dz, exponent) * gaussian)
        values["dx"].append(anglpdx(shell, dx, dy, dz, exponent) * gaussian)
        values["dy"].append(anglpdy(shell, dx, dy, dz, exponent) * gaussian)
        values["dz"].append(anglpdz(shell, dx, dy, dz, exponent) * gaussian)
        values["dxx"].append(anglpdxdx(shell, dx, dy, dz, exponent) * gaussian)
        values["dyy"].append(anglpdydy(shell, dx, dy, dz, exponent) * gaussian)
        values["dzz"].append(anglpdzdz(shell, dx, dy, dz, exponent) * gaussian)
    return values


def _dot(coefficients: list[float], start: int, amplitudes: list[float]) -> float:
    return sum(coefficients[start + index] * amplitudes[index] for index in range(len(amplitudes)))


def _orbital_column(coefficients: list[float], orbital: int, nprim: int) -> int:
    return nprim * (orbital - 1)


def evaluate_grid(
    wfx: Wfx,
    job: str,
    quality: int,
    directory: Path,
    orbital: int = 1,
    choice: int = 0,
    method: str = "SCF",
) -> list[float]:
    geometry = grid_geometry(wfx, quality, directory)
    nx, ny, nz = geometry["counts"]
    origin = geometry["origin"]
    step = geometry["step"]
    nprim = wfx.nprim
    filled = wfx.alpha_electrons or (wfx.electrons // 2 if wfx.electrons else 0)
    if job == "density" and wfx.occupations:
        last = 0
        for index, occupation in enumerate(wfx.occupations[: max(filled, 1)]):
            if occupation >= 0.00001:
                last = index + 1
        if last:
            filled = last
    values: list[float] = []
    for i in range(nx):
        x = origin[0] + i * step
        for j in range(ny):
            y = origin[1] + j * step
            for k in range(nz):
                z = origin[2] + k * step
                amplitudes = _amplitudes(wfx, geometry, x, y, z)
                values.append(_voxel(wfx, job, amplitudes, nprim, filled, orbital, choice, method))
    return values


def _basis_count(wfx: Wfx) -> int:
    if wfx.occupied:
        return wfx.occupied
    if wfx.beta_electrons and wfx.occupations and len(wfx.occupations) % 2 == 0:
        return len(wfx.occupations) // 2
    return len(wfx.occupations) or len(wfx.energies)


def _electron_counts(wfx: Wfx, method: str) -> tuple[int, int, int]:
    nbasis = _basis_count(wfx)
    n_alpha = wfx.alpha_electrons or (wfx.electrons // 2 if wfx.electrons else nbasis)
    n_beta = wfx.beta_electrons or (wfx.electrons // 2 if wfx.electrons else nbasis)
    if method == "CI":
        for index in range(nbasis):
            if index < len(wfx.occupations) and wfx.occupations[index] >= 0.00001:
                n_alpha = index + 1
            if nbasis + index < len(wfx.occupations) and wfx.occupations[nbasis + index] >= 0.00001:
                n_beta = index + 1
    return nbasis, n_alpha, n_beta


def _psi(coefficients: list[float], column: int, amplitudes: list[float]) -> float:
    return _dot(coefficients, column * len(amplitudes), amplitudes)


def _density_sum(wfx: Wfx, amplitudes: list[float], columns: range, occupations: list[float], offset: int) -> float:
    total = 0.0
    for index in columns:
        psi = _psi(wfx.coefficients, offset + index, amplitudes)
        total += occupations[index] * psi * psi
    return total


def _gradient_sum(wfx: Wfx, amplitudes: dict[str, list[float]], count: int, offset: int) -> float:
    """Gradient norm. The C++ multiplies by occnums[aa], the front of the occupation list, for every spin."""
    total = 0.0
    for index in range(count):
        psi = _psi(wfx.coefficients, offset + index, amplitudes["value"])
        dx = _psi(wfx.coefficients, offset + index, amplitudes["dx"])
        dy = _psi(wfx.coefficients, offset + index, amplitudes["dy"])
        dz = _psi(wfx.coefficients, offset + index, amplitudes["dz"])
        occupation = wfx.occupations[index]
        gx = 2.0 * occupation * psi * dx
        gy = 2.0 * occupation * psi * dy
        gz = 2.0 * occupation * psi * dz
        total += gx * gx + gy * gy + gz * gz
    return math.sqrt(total)


def _laplacian_sum(wfx: Wfx, amplitudes: dict[str, list[float]], count: int, offset: int, sign: float) -> float:
    total = 0.0
    for index in range(count):
        psi = _psi(wfx.coefficients, offset + index, amplitudes["value"])
        dx = _psi(wfx.coefficients, offset + index, amplitudes["dx"])
        dy = _psi(wfx.coefficients, offset + index, amplitudes["dy"])
        dz = _psi(wfx.coefficients, offset + index, amplitudes["dz"])
        dxx = _psi(wfx.coefficients, offset + index, amplitudes["dxx"])
        dyy = _psi(wfx.coefficients, offset + index, amplitudes["dyy"])
        dzz = _psi(wfx.coefficients, offset + index, amplitudes["dzz"])
        piece = (dx * dx + psi * dxx) + (dy * dy + psi * dyy) + (dz * dz + psi * dzz)
        total += sign * 2.0 * wfx.occupations[index] * piece
    return total


def _voxel(
    wfx: Wfx,
    job: str,
    amplitudes: dict[str, list[float]],
    nprim: int,
    filled: int,
    orbital: int,
    choice: int,
    method: str = "SCF",
) -> float:
    coefficients = wfx.coefficients
    if job == "orbital":
        return _dot(coefficients, _orbital_column(coefficients, orbital, nprim), amplitudes["value"])
    if job == "density":
        total = 0.0
        for index in range(filled):
            psi = _dot(coefficients, nprim * index, amplitudes["value"])
            total += wfx.occupations[index] * psi * psi
        return total
    if job == "gradient-norm":
        total = 0.0
        for index in range(filled):
            psi = _dot(coefficients, nprim * index, amplitudes["value"])
            dx = _dot(coefficients, nprim * index, amplitudes["dx"])
            dy = _dot(coefficients, nprim * index, amplitudes["dy"])
            dz = _dot(coefficients, nprim * index, amplitudes["dz"])
            occupation = wfx.occupations[index]
            gx = 2.0 * occupation * psi * dx
            gy = 2.0 * occupation * psi * dy
            gz = 2.0 * occupation * psi * dz
            total += gx * gx + gy * gy + gz * gz
        return math.sqrt(total)
    if job == "laplacian":
        total = 0.0
        for index in range(filled):
            psi = _dot(coefficients, nprim * index, amplitudes["value"])
            dx = _dot(coefficients, nprim * index, amplitudes["dx"])
            dy = _dot(coefficients, nprim * index, amplitudes["dy"])
            dz = _dot(coefficients, nprim * index, amplitudes["dz"])
            dxx = _dot(coefficients, nprim * index, amplitudes["dxx"])
            dyy = _dot(coefficients, nprim * index, amplitudes["dyy"])
            dzz = _dot(coefficients, nprim * index, amplitudes["dzz"])
            piece = (dx * dx + psi * dxx) + (dy * dy + psi * dyy) + (dz * dz + psi * dzz)
            total += 2.0 * wfx.occupations[index] * piece
        return total
    if job == "hole-particle":
        energy = wfx.energies[orbital - 1]
        psi = _dot(coefficients, _orbital_column(coefficients, orbital, nprim), amplitudes["value"])
        signed = energy * energy * psi * psi
        return -signed if orbital <= filled else signed
    if job == "transition":
        energy = wfx.energies[orbital - 1]
        left = _dot(coefficients, _orbital_column(coefficients, orbital, nprim), amplitudes["value"])
        right = _dot(coefficients, _orbital_column(coefficients, orbital + 1, nprim), amplitudes["value"])
        return energy * left * right
    if job in ("density-alpha", "density-beta", "density-total", "density-spin"):
        nbasis, n_alpha, n_beta = _electron_counts(wfx, method)
        alpha = _density_sum(wfx, amplitudes["value"], range(n_alpha), wfx.occupations, 0)
        beta_occ = wfx.occupations[nbasis : nbasis + n_beta]
        beta = _density_sum(wfx, amplitudes["value"], range(len(beta_occ)), beta_occ, nbasis)
        if job == "density-alpha":
            return alpha
        if job == "density-beta":
            return beta
        if job == "density-total":
            return alpha + beta
        return alpha - beta
    if job in ("gradient-alpha", "gradient-beta", "gradient-total", "gradient-spin"):
        _nbasis, n_alpha, n_beta = _electron_counts(wfx, "SCF")
        # wfx2gradientnormdensityalphabetacube choices 2 and 3 accumulate the alpha block only.
        if job == "gradient-beta":
            return _gradient_sum(wfx, amplitudes, n_beta, _basis_count(wfx))
        return _gradient_sum(wfx, amplitudes, n_alpha, 0)
    if job in ("laplacian-alpha", "laplacian-beta", "laplacian-total", "laplacian-spin"):
        nbasis, n_alpha, n_beta = _electron_counts(wfx, "SCF")
        alpha = _laplacian_sum(wfx, amplitudes, n_alpha, 0, 1.0)
        if job == "laplacian-alpha":
            return alpha
        beta = _laplacian_sum(wfx, amplitudes, n_beta, nbasis, 1.0 if job != "laplacian-spin" else -1.0)
        if job == "laplacian-beta":
            return beta
        return alpha + beta
    if job in ("hole-full", "particle-full", "transition-full"):
        nfill = wfx.alpha_electrons or (wfx.electrons // 2 if wfx.electrons else 0)
        total = 0.0
        for index in range(nfill):
            energy = wfx.energies[nfill - 1 - index]
            if energy <= 0.0001:
                continue
            if job == "hole-full":
                psi = _psi(wfx.coefficients, nfill - 1 - index, amplitudes["value"])
                total += energy * energy * psi * psi
            elif job == "particle-full":
                psi = _psi(wfx.coefficients, nfill + index, amplitudes["value"])
                total += energy * energy * psi * psi
            else:
                left = _psi(wfx.coefficients, nfill - 1 - index, amplitudes["value"])
                right = _psi(wfx.coefficients, nfill + index, amplitudes["value"])
                total += energy * left * right
        return -total if job == "hole-full" else total
    if job in ("detachment", "attachment"):
        nocc = _basis_count(wfx)
        minorb = None
        maxorb = None
        for index, energy in enumerate(wfx.energies[:nocc]):
            if energy <= -0.000001:
                minorb = index
            if energy >= 0.000001:
                maxorb = index
                break
        total = 0.0
        if job == "detachment":
            if minorb is None:
                raise ValueError("no orbital with energy <= -1e-6")
            columns = range(minorb + 1)
        else:
            if maxorb is None:
                raise ValueError("no orbital with energy >= 1e-6")
            columns = range(maxorb, nocc)
        for index in columns:
            psi = _psi(wfx.coefficients, index, amplitudes["value"])
            total += wfx.energies[index] * psi * psi
        return total
    channel = _spin_channel(job)
    if channel is not None:
        return _spin_voxel(wfx, job, channel, amplitudes["value"])
    raise ValueError(f"unknown wfx job {job}")


def _spin_channel(job: str) -> str | None:
    for channel in ("alpha", "beta", "total", "spin"):
        if job.endswith("-" + channel):
            return channel
    return None


def _combine(alpha: float, beta: float, channel: str, negate: bool) -> float:
    if channel == "alpha":
        value = alpha
    elif channel == "beta":
        value = beta
    elif channel == "spin":
        value = alpha - beta
    else:
        value = alpha + beta
    return -value if negate else value


def _lobe(wfx: Wfx, amplitudes: list[float], nbasis: int, nfill: int, offset: int, kind: str) -> float:
    """wfx2NTOHoleParticledensityalphabetatotalspin. Energy must exceed 0.0001."""
    total = 0.0
    for step in range(nfill):
        energy_index = offset + nfill - 1 - step
        if energy_index >= len(wfx.energies) or wfx.energies[energy_index] <= 0.0001:
            continue
        energy = wfx.energies[energy_index]
        if kind == "hole":
            psi = _psi(wfx.coefficients, offset + nfill - 1 - step, amplitudes)
            total += energy * energy * psi * psi
        elif kind == "particle":
            psi = _psi(wfx.coefficients, offset + nfill + step, amplitudes)
            total += energy * energy * psi * psi
        else:
            left = _psi(wfx.coefficients, offset + nfill - 1 - step, amplitudes)
            right = _psi(wfx.coefficients, offset + nfill + step, amplitudes)
            total += energy * left * right
    return total


def _window(wfx: Wfx, amplitudes: list[float], offset: int, count: int, kind: str) -> float:
    """Attachment and detachment for one spin block. The sign comes from the orbital energy."""
    minimum = None
    maximum = None
    for index in range(count):
        energy_index = offset + index
        if energy_index >= len(wfx.energies):
            break
        energy = wfx.energies[energy_index]
        if energy <= -0.000001:
            minimum = index
        if energy >= 0.000001:
            maximum = index
            break
    if kind == "detachment":
        if minimum is None:
            raise ValueError("no orbital with energy <= -1e-6")
        columns = range(minimum + 1)
    else:
        if maximum is None:
            raise ValueError("no orbital with energy >= 1e-6")
        columns = range(maximum, count)
    total = 0.0
    for index in columns:
        psi = _psi(wfx.coefficients, offset + index, amplitudes)
        total += wfx.energies[offset + index] * psi * psi
    return total


def _spin_voxel(wfx: Wfx, job: str, channel: str, amplitudes: list[float]) -> float:
    nbasis, n_alpha, n_beta = _electron_counts(wfx, "SCF")
    stem = job[: -(len(channel) + 1)]
    if stem in ("hole-full", "particle-full", "transition-full"):
        kind = "transition" if stem == "transition-full" else stem.split("-")[0]
        alpha = _lobe(wfx, amplitudes, nbasis, n_alpha, 0, kind)
        beta = _lobe(wfx, amplitudes, nbasis, n_beta, nbasis, kind)
        return _combine(alpha, beta, channel, stem == "hole-full")
    if stem in ("attachment", "detachment"):
        alpha = _window(wfx, amplitudes, 0, nbasis, stem)
        beta = _window(wfx, amplitudes, nbasis, nbasis, stem)
        return _combine(alpha, beta, channel, False)
    raise ValueError(f"unknown wfx job {job}")


def write_wfx_cube(path: Path, wfx: Wfx, geometry: dict, values: list[float], orbital_id: int) -> None:
    nx, ny, nz = geometry["counts"]
    origin = geometry["origin"]
    step = geometry["step"]
    lines = [
        f" wfx {path.stem}",
        " MO coefficients",
        f"{-wfx.natoms:5d}{origin[0]:12.6f}{origin[1]:12.6f}{origin[2]:12.6f}",
        f"{nx:5d}{step:12.6f}{0.0:12.6f}{0.0:12.6f}",
        f"{ny:5d}{0.0:12.6f}{step:12.6f}{0.0:12.6f}",
        f"{nz:5d}{0.0:12.6f}{0.0:12.6f}{step:12.6f}",
    ]
    for index, atomic_number in enumerate(wfx.atomic_numbers):
        lines.append(
            f"{atomic_number:5d}{wfx.charges[index]:12.6f}{wfx.coordinates[3 * index]:12.6f}"
            f"{wfx.coordinates[3 * index + 1]:12.6f}{wfx.coordinates[3 * index + 2]:12.6f}"
        )
    lines.append(f"{1:5d}{orbital_id:5d}")
    row: list[str] = []
    for index, value in enumerate(values):
        row.append(f"{value:14.5e}")
        if len(row) == 6 or (index + 1) % nz == 0:
            lines.append("".join(row))
            row = []
    if row:
        lines.append("".join(row))
    path.write_text("\n".join(lines) + "\n")


def wfx_cube(path: str, output: str, job: str, quality: int = 2, orbital: int = 1, method: str = "SCF") -> dict:
    wfx = Wfx(path)
    directory = Path(output).parent
    geometry = grid_geometry(wfx, quality, directory)
    values = evaluate_grid(wfx, job, quality, directory, orbital, method=method)
    orbital_id = orbital if job in ("orbital", "hole-particle", "transition") else 0
    write_wfx_cube(Path(output), wfx, geometry, values, orbital_id)
    return {
        "ok": True,
        "output": output,
        "job": job,
        "voxels": len(values),
        "counts": geometry["counts"],
        "minimum": min(values),
        "maximum": max(values),
    }
