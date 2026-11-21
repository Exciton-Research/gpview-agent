"""fchk to wfx conversion translated from ReadG09fchk.cpp.

Restricted closed shell and unrestricted are both written. Restricted open shell is not
a GPView path. Shell types -2 and -3 print ERROR in the C++ and are still expanded with
the Cartesian maps that follow that message.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

from gpview_agent.linalg import eig_sym, matmul, svd_std, transpose

ELEMENTS = (
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn "
    "Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce "
    "Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn "
    "Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg Cn Uut Fl "
    "Uup Lv Uus Uuo"
).split()

D_SHELLS = ((5, 2, 0, 0), (6, 0, 2, 0), (7, 0, 0, 2), (8, 1, 1, 0), (9, 1, 0, 1), (10, 0, 1, 1))
F_SHELLS = (
    (11, 3, 0, 0),
    (12, 0, 3, 0),
    (13, 0, 0, 3),
    (14, 2, 1, 0),
    (15, 2, 0, 1),
    (16, 0, 2, 1),
    (17, 1, 2, 0),
    (18, 1, 0, 2),
    (19, 0, 1, 2),
    (20, 1, 1, 1),
)


def d_fact(number: float) -> float:
    if number == 0.0 or number == -1.0:
        return 1.0
    result = 1.0
    cursor = number
    while cursor >= 1.0:
        result *= cursor
        cursor -= 2.0
    return result


def norm_const_un(exponent: float, ang_x: float, ang_y: float, ang_z: float) -> float:
    """GenFunc.cpp norm_const_un. pi is the hardcoded 3.1415926, not math.pi."""
    pi = 3.1415926
    angular = d_fact(2.0 * ang_x - 1.0) * d_fact(2.0 * ang_y - 1.0) * d_fact(2.0 * ang_z - 1.0)
    return (2.0 * exponent / pi) ** 0.75 * (4.0 * exponent) ** ((ang_x + ang_y + ang_z) * 0.5) / math.sqrt(angular)


def read_fchk(path: str | Path) -> dict:
    lines = Path(path).read_text(errors="replace").splitlines()
    scalars: dict[str, float | int] = {}
    arrays: dict[str, list[float]] = {}
    index = 0
    while index < len(lines):
        match = re.match(
            r"^(.*?)\s+([IR])\s+(?:N=\s*(\d+)|([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[EeDd][+-]?\d+)?))\s*$",
            lines[index].strip(),
        )
        if not match:
            index += 1
            continue
        label = re.sub(r"\s+", " ", match.group(1).strip()).lower()
        if match.group(3):
            count = int(match.group(3))
            values: list[float] = []
            index += 1
            while len(values) < count and index < len(lines):
                values.extend(float(token.replace("D", "E").replace("d", "e")) for token in lines[index].split())
                index += 1
            if len(values) < count:
                raise ValueError(f"fchk section ended early: {label}")
            arrays[label] = values[:count]
        else:
            raw = match.group(4).replace("D", "E").replace("d", "e")
            scalars[label] = int(raw) if match.group(2) == "I" else float(raw)
            index += 1
    return {"scalars": scalars, "arrays": arrays}


def _need(parsed: dict, label: str, array: bool = False):
    source = parsed["arrays"] if array else parsed["scalars"]
    if label not in source:
        raise ValueError(f"fchk section not found: {label}")
    return source[label]


def _optional(parsed: dict, label: str, default: float) -> float:
    value = parsed["scalars"].get(label, default)
    return float(value)


def expand_shells(parsed: dict) -> tuple[list[dict], list[int], list[str]]:
    shells = [int(value) for value in _need(parsed, "shell types", True)]
    per_shell = [int(value) for value in _need(parsed, "number of primitives per shell", True)]
    atoms = [int(value) for value in _need(parsed, "shell to atom map", True)]
    exponents = _need(parsed, "primitive exponents", True)
    contractions = _need(parsed, "contraction coefficients", True)
    sp = parsed["arrays"].get("p(s=p) contraction coefficients", [])
    primitives: list[dict] = []
    repeats: list[int] = []
    warnings: list[str] = []
    cursor = 0
    for index, shell in enumerate(shells):
        count = per_shell[index]
        block_exp = exponents[cursor : cursor + count]
        block_s = contractions[cursor : cursor + count]
        block_p = sp[cursor : cursor + count]
        center = atoms[index]
        if shell == 0:
            _append(primitives, repeats, center, block_exp, block_s, ((1, 0, 0, 0),))
        elif shell == 1:
            cartesian = ((2, 1, 0, 0), (3, 0, 1, 0), (4, 0, 0, 1))
            _append(primitives, repeats, center, block_exp, block_s, cartesian)
        elif shell == -1:
            if len(block_p) < count:
                raise ValueError("SP shell has no P(S=P) contraction coefficients")
            _append(primitives, repeats, center, block_exp, block_s, ((1, 0, 0, 0),))
            _append(primitives, repeats, center, block_exp, block_p, ((2, 1, 0, 0), (3, 0, 1, 0), (4, 0, 0, 1)))
        elif shell in (2, -2):
            if shell == -2:
                warnings.append("ERROR")
            _append(primitives, repeats, center, block_exp, block_s, D_SHELLS)
        elif shell in (3, -3):
            if shell == -3:
                warnings.append("ERROR")
            _append(primitives, repeats, center, block_exp, block_s, F_SHELLS)
        else:
            raise ValueError(f"unsupported shell type {shell}")
        cursor += count
    return primitives, repeats, warnings


def _append(primitives, repeats, center, exponents, contractions, shells) -> None:
    for ang_type, ang_x, ang_y, ang_z in shells:
        for exponent, contraction in zip(exponents, contractions):
            primitives.append(
                {
                    "center": center,
                    "type": ang_type,
                    "exponent": exponent,
                    "contraction": contraction,
                    "norm": norm_const_un(exponent, ang_x, ang_y, ang_z),
                }
            )
        repeats.append(len(exponents))


def spread_coefficients(molecular: list[list[float]], repeats: list[int], primitives: list[dict]) -> list[list[float]]:
    rows = []
    for orbital in molecular:
        expanded = []
        for basis, count in enumerate(repeats):
            expanded.extend([orbital[basis]] * count)
        rows.append(
            [
                expanded[index] * primitive["contraction"] * primitive["norm"]
                for index, primitive in enumerate(primitives)
            ]
        )
    return rows


def _square(values: list[float], nbasis: int) -> list[list[float]]:
    if len(values) < nbasis * nbasis:
        raise ValueError("MO coefficient section is shorter than nbasis * nbasis")
    return [values[row * nbasis : (row + 1) * nbasis] for row in range(nbasis)]


def _identity(size: int) -> list[list[float]]:
    return [[1.0 if i == j else 0.0 for j in range(size)] for i in range(size)]


def _phase_rows(matrix: list[list[float]]) -> list[list[float]]:
    """ntofchk2wfx row cleanup: flip a row whose first maximum is negative, then zero entries below 1e-6."""
    phased = []
    for row in matrix:
        largest = 0.0
        sign_source = 0.0
        for value in row:
            if abs(value) > largest:
                largest = abs(value)
                sign_source = value
        if sign_source < 0.0:
            row = [-value for value in row]
        phased.append([0.0 if value < 0.000001 else value for value in row])
    return phased


def _sci(value: float) -> str:
    return f"{value:20.8e}"


def _section(lines: list[str], tag: str, values: list[str], width: int | None = None) -> None:
    lines.append(f"<{tag}>")
    if width is None:
        lines.extend(values)
    else:
        row: list[str] = []
        for index, value in enumerate(values):
            row.append(value)
            if len(row) == width:
                lines.append("".join(row))
                row = []
        if row:
            lines.append("".join(row))
    lines.append(f"</{tag}>")


def write_wfx_file(
    parsed: dict,
    destination: Path,
    orbitals: list[dict],
    primitives: list[dict],
    title: str = " fchk2wfx",
) -> None:
    scalars = parsed["scalars"]
    numbers = [int(value) for value in _need(parsed, "atomic numbers", True)]
    charges = _need(parsed, "nuclear charges", True)
    coordinates = _need(parsed, "current cartesian coordinates", True)
    natoms = int(_need(parsed, "number of atoms"))
    nbasis = int(_need(parsed, "number of basis functions"))
    lines = [
        "<Title>",
        title,
        "</Title>",
        "<Keywords>",
        " GTO",
        "</Keywords>",
        "<Number of Nuclei>",
        f"{natoms:5d}",
        "</Number of Nuclei>",
        "<Number of Occupied Molecular Orbitals>",
        f"{nbasis:5d}",
        "</Number of Occupied Molecular Orbitals>",
        "<Number of Perturbations>",
        f"{0:5d}",
        "</Number of Perturbations>",
        "<Net Charge>",
        f"{int(_need(parsed, 'charge')):5d}",
        "</Net Charge>",
        "<Number of Electrons>",
        f"{int(_need(parsed, 'number of electrons')):5d}",
        "</Number of Electrons>",
        "<Number of Alpha Electrons>",
        f"{int(_need(parsed, 'number of alpha electrons')):5d}",
        "</Number of Alpha Electrons>",
        "<Number of Beta Electrons>",
        f"{int(_need(parsed, 'number of beta electrons')):5d}",
        "</Number of Beta Electrons>",
        "<Electronic Spin Multiplicity>",
        f"{int(_need(parsed, 'multiplicity')):5d}",
        "</Electronic Spin Multiplicity>",
        "<Number of Core Electrons>",
        f"{0:5d}",
        "</Number of Core Electrons>",
    ]
    names = []
    for index, atomic_number in enumerate(numbers):
        symbol = ELEMENTS[atomic_number - 1] if 1 <= atomic_number <= len(ELEMENTS) else "X"
        names.append(f"{symbol}{index + 1}".rjust(5))
    _section(lines, "Nuclear Names", names)
    _section(lines, "Atomic Numbers", [f"{value:5d}" for value in numbers])
    _section(lines, "Nuclear Charges", [_sci(value) for value in charges])
    coordinate_rows = []
    for index in range(natoms):
        coordinate_rows.append(
            _sci(coordinates[3 * index]) + _sci(coordinates[3 * index + 1]) + _sci(coordinates[3 * index + 2])
        )
    _section(lines, "Nuclear Cartesian Coordinates", coordinate_rows)
    _section(lines, "Number of Primitives", [f"{len(primitives):5d}"])
    _section(lines, "Primitive Centers", [f"{item['center']:20d}" for item in primitives], 5)
    _section(lines, "Primitive Types", [f"{item['type']:20d}" for item in primitives], 5)
    _section(lines, "Primitive Exponents", [_sci(item["exponent"]) for item in primitives], 5)
    _section(lines, "Molecular Orbital Occupation Numbers", [_sci(item["occupation"]) for item in orbitals])
    _section(lines, "Molecular Orbital Energies", [_sci(item["energy"]) for item in orbitals])
    _section(lines, "Molecular Orbital Spin Types", [f"{item['spin']:>20}" for item in orbitals])
    lines.append("<Molecular Orbital Primitive Coefficients>")
    for index, orbital in enumerate(orbitals):
        lines.extend(["<MO Number>", str(index + 1), "</MO Number>"])
        row: list[str] = []
        for primitive_index, value in enumerate(orbital["coefficients"]):
            row.append(_sci(value))
            if primitive_index % 5 == 4:
                lines.append("".join(row))
                row = []
        if row:
            lines.append("".join(row))
    lines.append("</Molecular Orbital Primitive Coefficients>")
    lines.extend(
        [
            "<Energy = T + Vne + Vee + Vnn>",
            _sci(_optional(parsed, "total energy", 1.0)),
            "</Energy = T + Vne + Vee + Vnn>",
            "<Virial Ratio (-V/T)>",
            _sci(_optional(parsed, "virial ratio", 1.0)),
            "</Virial Ratio (-V/T)>",
        ]
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(lines) + "\n")


def _closed_shell_occupations(nbasis: int, alpha: int, beta: int) -> list[float]:
    values = []
    for index in range(nbasis):
        if index >= alpha and index >= beta:
            values.append(0.0)
        else:
            number = 0.0
            if index <= alpha - 1:
                number += 1.0
            if index <= beta - 1:
                number += 1.0
            values.append(number)
    return values


def _spin_occupations(nbasis: int, electrons: int) -> list[float]:
    return [1.0 if index <= electrons - 1 else 0.0 for index in range(nbasis)]


def mo_orbitals(parsed: dict, unrestricted: bool, primitives: list[dict], repeats: list[int]) -> list[dict]:
    nbasis = int(_need(parsed, "number of basis functions"))
    alpha_electrons = int(_need(parsed, "number of alpha electrons"))
    beta_electrons = int(_need(parsed, "number of beta electrons"))
    alpha = _square(_need(parsed, "alpha mo coefficients", True), nbasis)
    alpha_energy = _need(parsed, "alpha orbital energies", True)
    if unrestricted:
        beta = _square(_need(parsed, "beta mo coefficients", True), nbasis)
        beta_energy = _need(parsed, "beta orbital energies", True)
        alpha_coeff = spread_coefficients(alpha, repeats, primitives)
        beta_coeff = spread_coefficients(beta, repeats, primitives)
        orbitals = []
        for index in range(nbasis):
            orbitals.append(
                {
                    "occupation": _spin_occupations(nbasis, alpha_electrons)[index],
                    "energy": alpha_energy[index],
                    "spin": "Alpha",
                    "coefficients": alpha_coeff[index],
                }
            )
        for index in range(nbasis):
            orbitals.append(
                {
                    "occupation": _spin_occupations(nbasis, beta_electrons)[index],
                    "energy": beta_energy[index],
                    "spin": "Beta",
                    "coefficients": beta_coeff[index],
                }
            )
        return orbitals
    occupations = _closed_shell_occupations(nbasis, alpha_electrons, beta_electrons)
    coefficients = spread_coefficients(alpha, repeats, primitives)
    return [
        {
            "occupation": occupations[index],
            "energy": alpha_energy[index],
            "spin": "Alpha and Beta",
            "coefficients": coefficients[index],
        }
        for index in range(nbasis)
    ]


def fchk_to_wfx(path: str, output: str, unrestricted: bool = False) -> dict:
    parsed = read_fchk(path)
    primitives, repeats, warnings = expand_shells(parsed)
    orbitals = mo_orbitals(parsed, unrestricted, primitives, repeats)
    destination = Path(output)
    write_wfx_file(parsed, destination, orbitals, primitives)
    return {
        "ok": True,
        "output": str(destination),
        "primitives": len(primitives),
        "orbitals": len(orbitals),
        "warnings": warnings,
        "shell": "unrestricted" if unrestricted else "restricted",
    }


def _load_matrix(path: Path, nbasis: int) -> list[list[float]]:
    values = [float(token.replace("D", "E").replace("d", "e")) for token in path.read_text().split()]
    if len(values) >= nbasis * nbasis:
        return [values[row * nbasis : (row + 1) * nbasis] for row in range(nbasis)]
    expected = nbasis * (nbasis + 1) // 2
    if len(values) < expected:
        raise ValueError(f"{path} does not contain a {nbasis} matrix")
    matrix = [[0.0] * nbasis for _ in range(nbasis)]
    cursor = 0
    for row in range(nbasis):
        for col in range(row + 1):
            matrix[row][col] = matrix[col][row] = values[cursor]
            cursor += 1
    return matrix


def _triangle(values: list[float], nbasis: int) -> list[list[float]]:
    matrix = [[0.0] * nbasis for _ in range(nbasis)]
    cursor = 0
    for row in range(nbasis):
        for col in range(row + 1):
            matrix[row][col] = matrix[col][row] = values[cursor]
            cursor += 1
    return matrix


def _save_matrix(path: Path, matrix: list[list[float]]) -> None:
    path.write_text("\n".join(" ".join(f"{value:.16e}" for value in row) for row in matrix) + "\n")


def _save_vector(path: Path, values: list[float]) -> None:
    path.write_text("\n".join(f"{value:.16e}" for value in values) + "\n")


def _transform(density: list[list[float]], overlap_root: list[list[float]], molecular: list[list[float]], reverse: bool) -> tuple[list[float], list[list[float]]]:
    values, vectors = eig_sym(matmul(overlap_root, matmul(density, overlap_root)))
    coefficients = matmul(transpose(vectors), matmul(overlap_root, transpose(molecular)))
    if reverse:
        values = list(reversed(values))
        coefficients = list(reversed(coefficients))
    return values, coefficients


def _orbitals_from_vectors(values: list[float], coefficients: list[list[float]], repeats, primitives, kind: str) -> list[dict]:
    spread = spread_coefficients(coefficients, repeats, primitives)
    scale = math.sqrt(2.0) if kind == "NTO" else 1.0
    return [
        {
            "occupation": scale * values[index],
            "energy": scale * values[index],
            "spin": kind,
            "coefficients": spread[index],
        }
        for index in range(len(values))
    ]


def _root(overlap: list[list[float]]) -> list[list[float]]:
    values, vectors = eig_sym(overlap)
    if any(value < 0.0 for value in values):
        raise ValueError("overlap eigenvalue is negative")
    size = len(values)
    scaled = [[vectors[row][col] * math.sqrt(values[col]) for col in range(size)] for row in range(size)]
    return matmul(scaled, transpose(vectors))


def natural_orbitals(fchk: str, overlap: str, output: str, mode: str = "ci", nstates: int = 1, keyword: str = "state-current") -> dict:
    """computeNO reverses the spectrum. computerhoNO does the same after multiplying the AO density by 2."""
    if mode == "unrestricted":
        return _unrestricted_orbitals(fchk, overlap, output, nstates, "NO")
    parsed = read_fchk(fchk)
    nbasis = int(_need(parsed, "number of basis functions"))
    molecular = _square(_need(parsed, "alpha mo coefficients", True), nbasis)
    root = _root(_load_matrix(Path(overlap), nbasis))
    primitives, repeats, warnings = expand_shells(parsed)
    directory = Path(output)
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    if mode == "ci":
        density = _triangle(_need(parsed, "total ci density", True), nbasis)
        values, vectors = _transform(density, root, molecular, True)
        _write_pair(directory, keyword, "NO", values, vectors, parsed, primitives, repeats, written)
    elif mode == "rho":
        for state in range(1, nstates + 1):
            density = _scale(_load_matrix(directory / f"pdmAO-{state}.txt", nbasis), 2.0)
            values, vectors = _transform(density, root, molecular, True)
            _write_pair(directory, f"state{state}", "NO", values, vectors, parsed, primitives, repeats, written)
    else:
        raise ValueError("natural orbital mode is ci or rho")
    return {"ok": True, "files": written, "warnings": warnings, "mode": mode}


def natural_difference_orbitals(fchk: str, overlap: str, output: str, mode: str = "ci", nstates: int = 1, keyword: str = "state-current") -> dict:
    """computeNDO diagonalizes S^{1/2}(CI - SCF)S^{1/2} and does not reverse the eigenvalues."""
    if mode == "unrestricted":
        return _unrestricted_orbitals(fchk, overlap, output, nstates, "NDO")
    parsed = read_fchk(fchk)
    nbasis = int(_need(parsed, "number of basis functions"))
    molecular = _square(_need(parsed, "alpha mo coefficients", True), nbasis)
    root = _root(_load_matrix(Path(overlap), nbasis))
    scf = _triangle(_need(parsed, "total scf density", True), nbasis)
    primitives, repeats, warnings = expand_shells(parsed)
    directory = Path(output)
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    if mode == "ci":
        density = _triangle(_need(parsed, "total ci density", True), nbasis)
        difference = _subtract(density, scf)
        values, vectors = _transform(difference, root, molecular, False)
        _write_pair(directory, keyword, "NDO", values, vectors, parsed, primitives, repeats, written)
    elif mode == "rho":
        for state in range(1, nstates + 1):
            density = _load_matrix(directory / f"pdmAO-{state}.txt", nbasis)
            difference = _subtract(_scale(density, 2.0), scf)
            values, vectors = _transform(difference, root, molecular, False)
            _write_pair(directory, f"state{state}", "NDO", values, vectors, parsed, primitives, repeats, written)
    else:
        raise ValueError("natural difference mode is ci or rho")
    return {"ok": True, "files": written, "warnings": warnings, "mode": mode}


def _spin_orbitals(values, coefficients, repeats, primitives, kind: str, spin: str) -> list[dict]:
    spread = spread_coefficients(coefficients, repeats, primitives)
    scale = math.sqrt(2.0) if kind == "NTO" else 1.0
    return [
        {
            "occupation": scale * values[index],
            "energy": scale * values[index],
            "spin": spin,
            "coefficients": spread[index],
        }
        for index in range(len(values))
    ]


def _unrestricted_orbitals(fchk: str, overlap: str, output: str, nstates: int, kind: str) -> dict:
    """computerhoNOURCS and computerhoNDOURCS. Each state has an alpha file and a beta file."""
    parsed = read_fchk(fchk)
    nbasis = int(_need(parsed, "number of basis functions"))
    alpha_mo = _square(_need(parsed, "alpha mo coefficients", True), nbasis)
    beta_mo = _square(_need(parsed, "beta mo coefficients", True), nbasis)
    root = _root(_load_matrix(Path(overlap), nbasis))
    primitives, repeats, warnings = expand_shells(parsed)
    directory = Path(output)
    directory.mkdir(parents=True, exist_ok=True)
    scf_alpha = scf_beta = None
    if kind == "NDO":
        scf_alpha = _load_matrix(directory / "denscf-alpha.txt", nbasis)
        scf_beta = _load_matrix(directory / "denscf-beta.txt", nbasis)
    written = []
    for state in range(1, nstates + 1):
        alpha_density = _load_matrix(directory / f"pdmaAO-{state}.txt", nbasis)
        beta_density = _load_matrix(directory / f"pdmbAO-{state}.txt", nbasis)
        if kind == "NDO":
            alpha_density = _subtract(alpha_density, scf_alpha)
            beta_density = _subtract(beta_density, scf_beta)
        alpha_values, alpha_vectors = _transform(_scale(alpha_density, 2.0), root, alpha_mo, kind == "NO")
        beta_values, beta_vectors = _transform(_scale(beta_density, 2.0), root, beta_mo, kind == "NO")
        _save_vector(directory / f"state-alpha{state}-{kind}-eigval.txt", alpha_values)
        _save_matrix(directory / f"state-alpha{state}-{kind}-eigvec.txt", alpha_vectors)
        _save_vector(directory / f"state-beta{state}-{kind}-eigval.txt", beta_values)
        _save_matrix(directory / f"state-beta{state}-{kind}-eigvec.txt", beta_vectors)
        orbitals = _spin_orbitals(alpha_values, alpha_vectors, repeats, primitives, kind, "Alpha")
        orbitals.extend(_spin_orbitals(beta_values, beta_vectors, repeats, primitives, kind, "Beta"))
        wfx_path = directory / f"state{state}-{kind}-fchk2wfx.wfx"
        write_wfx_file(parsed, wfx_path, orbitals, primitives)
        written.append(str(wfx_path))
    return {"ok": True, "files": written, "warnings": warnings, "mode": "unrestricted"}


def _nto_spin(density, root, molecular, nocc: int, nvirt: int) -> tuple[list[float], list[list[float]]]:
    """One spin block of computeNTObyTDMAOURCS, including the 1e-6 phase cleanup."""
    nbasis = len(molecular)
    transformed = matmul(root, matmul(density, root))
    u_matrix, singular, v_matrix = svd_std(transformed)
    singular = [value / math.sqrt(2.0) for value in singular]
    occupied = matmul(transpose(u_matrix), matmul(root, transpose(molecular)))
    virtual = matmul(transpose(v_matrix), matmul(root, transpose(molecular)))
    eigenvalues = [0.0] * nbasis
    vectors = [[0.0] * nbasis for _ in range(nbasis)]
    placed = 0
    for index, value in enumerate(singular):
        if value < 0.000001:
            continue
        hole_position = max(range(nbasis), key=lambda col: abs(occupied[index][col])) + 1
        particle_position = max(range(nbasis), key=lambda col: abs(virtual[index][col])) + 1
        if hole_position <= nocc and particle_position > nocc:
            eigenvalues[nocc - 1 - placed] = value
            eigenvalues[nocc + placed] = value
            for column in range(nocc):
                vectors[nocc - 1 - placed][column] = occupied[index][column]
            for column in range(nvirt):
                vectors[nocc + placed][nocc + column] = virtual[index][nocc + column]
            placed += 1
        if placed >= nocc:
            break
    return eigenvalues, _phase_rows(vectors)


def natural_transition_unrestricted(
    fchk: str,
    overlap: str,
    output: str,
    nstates: int = 1,
    nfc: int = 0,
    nfv: int = 0,
    noa: int = 0,
    nva: int = 0,
    nob: int = 0,
    nvb: int = 0,
) -> dict:
    """computeNTObyTDMAOURCS. Alpha reads ptdmaAO-k.txt. Beta reads ptdmbAO-k.txt."""
    parsed = read_fchk(fchk)
    nbasis = int(_need(parsed, "number of basis functions"))
    noa = noa or int(_need(parsed, "number of alpha electrons"))
    nob = nob or int(_need(parsed, "number of beta electrons"))
    nva = nva or (nbasis - noa - nfc - nfv)
    nvb = nvb or (nbasis - nob - nfc - nfv)
    nocc_alpha = nfc + noa
    nocc_beta = nfc + nob
    alpha_mo = _square(_need(parsed, "alpha mo coefficients", True), nbasis)
    beta_mo = _square(_need(parsed, "beta mo coefficients", True), nbasis)
    root = _root(_load_matrix(Path(overlap), nbasis))
    primitives, repeats, warnings = expand_shells(parsed)
    directory = Path(output)
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for state in range(1, nstates + 1):
        alpha_density = _load_matrix(directory / f"ptdmaAO-{state}.txt", nbasis)
        beta_density = _load_matrix(directory / f"ptdmbAO-{state}.txt", nbasis)
        alpha_values, alpha_vectors = _nto_spin(alpha_density, root, alpha_mo, nocc_alpha, nfv + nva)
        beta_values, beta_vectors = _nto_spin(beta_density, root, beta_mo, nocc_beta, nfv + nvb)
        _save_vector(directory / f"state-alpha{state}-NTO-eigval.txt", alpha_values)
        _save_matrix(directory / f"state-alpha{state}-NTO-eigvec.txt", alpha_vectors)
        _save_vector(directory / f"state-beta{state}-NTO-eigval.txt", beta_values)
        _save_matrix(directory / f"state-beta{state}-NTO-eigvec.txt", beta_vectors)
        orbitals = _spin_orbitals(alpha_values, alpha_vectors, repeats, primitives, "NTO", "Alpha")
        orbitals.extend(_spin_orbitals(beta_values, beta_vectors, repeats, primitives, "NTO", "Beta"))
        wfx_path = directory / f"state{state}-NTO-fchk2wfx.wfx"
        write_wfx_file(parsed, wfx_path, orbitals, primitives)
        written.append(str(wfx_path))
    return {"ok": True, "files": written, "warnings": warnings, "mode": "unrestricted"}


def _scale(matrix: list[list[float]], factor: float) -> list[list[float]]:
    return [[value * factor for value in row] for row in matrix]


def _subtract(left: list[list[float]], right: list[list[float]]) -> list[list[float]]:
    return [[left[i][j] - right[i][j] for j in range(len(left))] for i in range(len(left))]


def _write_pair(directory, keyword, kind, values, vectors, parsed, primitives, repeats, written) -> None:
    value_path = directory / f"{keyword}-{kind}-eigval.txt"
    vector_path = directory / f"{keyword}-{kind}-eigvec.txt"
    wfx_path = directory / f"{keyword}-{kind}-fchk2wfx.wfx"
    _save_vector(value_path, values)
    _save_matrix(vector_path, vectors)
    orbitals = _orbitals_from_vectors(values, vectors, repeats, primitives, kind)
    write_wfx_file(parsed, wfx_path, orbitals, primitives)
    written.extend([str(value_path), str(vector_path), str(wfx_path)])


def natural_transition_cis(
    fchk: str,
    x_plus_y: str,
    x_minus_y: str,
    output: str,
    nfc: int = 0,
    nfv: int = 0,
    noa: int = 0,
    nva: int = 0,
    keyword: str = "state1",
) -> dict:
    """computentoRCS: T = (X+Y + X-Y) / 2, then the SVD is packed into occupied and virtual blocks."""
    parsed = read_fchk(fchk)
    nbasis = int(_need(parsed, "number of basis functions"))
    plus = _raw_matrix(Path(x_plus_y))
    minus = _raw_matrix(Path(x_minus_y))
    if len(plus) != len(minus) or len(plus[0]) != len(minus[0]):
        raise ValueError("X+Y and X-Y have different shapes")
    rows = len(plus)
    cols = len(plus[0])
    noa = noa or rows
    nva = nva or cols
    transition = [[0.5 * (plus[i][j] + minus[i][j]) for j in range(cols)] for i in range(rows)]
    directory = Path(output)
    directory.mkdir(parents=True, exist_ok=True)
    _save_matrix(directory / f"{keyword}-TDM-O2V.txt", transition)
    u_matrix, singular, v_matrix = svd_std(transition)
    if len(singular) < noa:
        raise ValueError("X+Y has fewer singular values than occupied orbitals")
    u_rows = transpose(u_matrix)
    v_rows = transpose(v_matrix)
    vectors = [[0.0] * nbasis for _ in range(nbasis)]
    for i in range(noa):
        for j in range(noa):
            vectors[nfc + i][nfc + j] = u_rows[noa - 1 - i][j]
    for i in range(noa):
        for j in range(nva + nfv):
            vectors[nfc + noa + i][nfc + noa + j] = v_rows[i][j]
    vectors = _phase_rows(vectors)
    eigenvalues = [0.0] * nbasis
    for i in range(noa):
        eigenvalues[nfc + i] = singular[noa - 1 - i]
        eigenvalues[noa + nfc + i] = singular[i]
    return _finish_nto(parsed, output, keyword, eigenvalues, vectors, singular, "SVD")


def natural_transition_tdm(
    fchk: str,
    overlap: str,
    output: str,
    nstates: int = 1,
    nfc: int = 0,
    nfv: int = 0,
    noa: int = 0,
    nva: int = 0,
) -> dict:
    """computeNTObyTDMAO. The AO transition matrix is Löwdin-transformed before the SVD."""
    parsed = read_fchk(fchk)
    nbasis = int(_need(parsed, "number of basis functions"))
    noa = noa or int(_need(parsed, "number of alpha electrons"))
    nva = nva or (nbasis - noa - nfc - nfv)
    nocc = nfc + noa
    nvirt = nfv + nva
    molecular = _square(_need(parsed, "alpha mo coefficients", True), nbasis)
    root = _root(_load_matrix(Path(overlap), nbasis))
    directory = Path(output)
    written = []
    participation = []
    for state in range(1, nstates + 1):
        density = _load_matrix(directory / f"ptdmaAO-{state}.txt", nbasis)
        transformed = matmul(root, matmul(density, root))
        u_matrix, singular, v_matrix = svd_std(transformed)
        singular = [value / math.sqrt(2.0) for value in singular]
        occupied = matmul(transpose(u_matrix), matmul(root, transpose(molecular)))
        virtual = matmul(transpose(v_matrix), matmul(root, transpose(molecular)))
        u_rows = transpose(u_matrix)
        v_rows = transpose(v_matrix)
        eigenvalues = [0.0] * nbasis
        vectors = [[0.0] * nbasis for _ in range(nbasis)]
        largest_u = [[0.0] * nbasis for _ in range(3)]
        largest_v = [[0.0] * nbasis for _ in range(3)]
        placed = 0
        for index, value in enumerate(singular):
            if value < 0.000001:
                continue
            hole_position = max(range(nbasis), key=lambda col: abs(occupied[index][col])) + 1
            particle_position = max(range(nbasis), key=lambda col: abs(virtual[index][col])) + 1
            if hole_position <= nocc and particle_position > nocc:
                eigenvalues[nocc - 1 - placed] = value
                eigenvalues[nocc + placed] = value
                for column in range(nocc):
                    vectors[nocc - 1 - placed][column] = occupied[index][column]
                for column in range(nvirt):
                    vectors[nocc + placed][nocc + column] = virtual[index][nocc + column]
                placed += 1
                if placed <= 3:
                    largest_u[placed - 1] = u_rows[index][:]
                    largest_v[placed - 1] = v_rows[index][:]
            if placed >= nocc:
                break
        vectors = _phase_rows(vectors)
        keyword = f"state{state}"
        _save_vector(directory / f"{keyword}-NTO-eigval.txt", eigenvalues)
        _save_matrix(directory / f"{keyword}-NTO-eigvec.txt", vectors)
        _save_matrix(directory / f"{keyword}-NTO-eigvecU.txt", transpose(largest_u))
        _save_matrix(directory / f"{keyword}-NTO-eigvecV.txt", transpose(largest_v))
        primitives, repeats, _warnings = expand_shells(parsed)
        wfx_path = directory / f"{keyword}-NTO-fchk2wfx.wfx"
        write_wfx_file(parsed, wfx_path, _orbitals_from_vectors(eigenvalues, vectors, repeats, primitives, "NTO"), primitives)
        written.append(str(wfx_path))
        square = sum(value * value for value in eigenvalues)
        fourth = sum(value ** 4 for value in eigenvalues)
        participation.append(None if fourth == 0.0 else square * square / fourth)
    return {"ok": True, "files": written, "participation": participation}


def _raw_matrix(path: Path) -> list[list[float]]:
    rows = []
    for line in path.read_text().splitlines():
        if line.strip():
            rows.append([float(token.replace("D", "E").replace("d", "e")) for token in line.split()])
    if not rows or any(len(row) != len(rows[0]) for row in rows):
        raise ValueError(f"{path} is not a rectangular matrix")
    return rows


def _finish_nto(parsed, output, keyword, eigenvalues, vectors, singular, stem) -> dict:
    directory = Path(output)
    directory.mkdir(parents=True, exist_ok=True)
    primitives, repeats, warnings = expand_shells(parsed)
    value_path = directory / f"{keyword}-{stem}-S.txt" if stem == "SVD" else directory / f"{keyword}-NTO-eigval.txt"
    vector_path = directory / f"{keyword}-{stem}-VEC.txt" if stem == "SVD" else directory / f"{keyword}-NTO-eigvec.txt"
    if stem == "SVD":
        _save_vector(directory / f"{keyword}-SVD-S.txt", singular)
        _save_matrix(directory / f"{keyword}-SVD-VEC.txt", vectors)
        value_path = directory / f"{keyword}-SVD-S.txt"
        vector_path = directory / f"{keyword}-SVD-VEC.txt"
    wfx_path = directory / f"{keyword}-NTO-fchk2wfx.wfx"
    write_wfx_file(parsed, wfx_path, _orbitals_from_vectors(eigenvalues, vectors, repeats, primitives, "NTO"), primitives)
    square = sum(value * value for value in singular)
    fourth = sum(value ** 4 for value in singular)
    return {
        "ok": True,
        "files": [str(value_path), str(vector_path), str(wfx_path)],
        "participation": None if fourth == 0.0 else square * square / fourth,
        "warnings": warnings,
    }


def nto_from_energies(fchk: str, output: str, keyword: str = "NNTO") -> dict:
    """NTOvecconvert copies alpha orbital energies into sqrt(|e|/2) and leaves the vectors as identity."""
    parsed = read_fchk(fchk)
    nbasis = int(_need(parsed, "number of basis functions"))
    energies = _need(parsed, "alpha orbital energies", True)
    values = [math.sqrt(abs(value)) / math.sqrt(2.0) for value in energies[:nbasis]]
    vectors = _identity(nbasis)
    primitives, repeats, warnings = expand_shells(parsed)
    destination = Path(output) / f"{keyword}-NTO-fchk2wfx.wfx"
    write_wfx_file(parsed, destination, _orbitals_from_vectors(values, vectors, repeats, primitives, "NTO"), primitives)
    return {"ok": True, "output": str(destination), "warnings": warnings}
