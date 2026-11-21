"""Text rwfdump extraction translated from ReadG09rwf.cpp."""

from __future__ import annotations

from pathlib import Path


def _tokens(path: Path) -> list[str]:
    return Path(path).read_text(errors="replace").split()


def _fortran(token: str) -> str:
    return token.replace("D", "e").replace("d", "e")


def find_integer(path: Path, word: str) -> int:
    tokens = _tokens(path)
    for index, token in enumerate(tokens):
        if token == word and index + 1 < len(tokens):
            try:
                return int(tokens[index + 1])
            except ValueError:
                return 0
    return 0


def _after_marker(tokens: list[str]) -> list[str]:
    try:
        start = tokens.index("right):") + 1
    except ValueError as exc:
        raise ValueError("rwf dump has no right): marker") from exc
    return tokens[start:]


def _write_triangle(path: Path, values: list[str], nbasis: int) -> None:
    cursor = 0
    rows = []
    for row in range(1, nbasis + 1):
        piece = values[cursor : cursor + row]
        cursor += row
        rows.append("".join(f"{_fortran(token):>20}" for token in piece))
    path.write_text("\n".join(rows) + "\n")


def _write_square(path: Path, values: list[str], nbasis: int) -> None:
    rows = []
    for row in range(nbasis):
        piece = values[row * nbasis : (row + 1) * nbasis]
        rows.append("".join(f"{_fortran(token):>20}" for token in piece))
    path.write_text("\n".join(rows) + "\n")


HALF_NAMES = {
    514: "overlap.txt",
    524: "mocoe-alpha.txt",
    526: "mocoe-beta.txt",
    528: "denscf-alpha.txt",
    530: "denscf-beta.txt",
    532: "denscf-total.txt",
    534: "denscf-spin.txt",
    536: "fockra.txt",
    538: "fockrb.txt",
}
SQUARE_NAMES = {524: "MOra.txt", 526: "MOrb.txt"}


def extract_record(path: str, outdir: str, record: int, nbasis: int, nstates: int = 0, mseek: int = 0, noa: int = 0, nob: int = 0, nva: int = 0, nvb: int = 0) -> dict:
    source = Path(path)
    destination = Path(outdir)
    destination.mkdir(parents=True, exist_ok=True)
    if nbasis == 0 and record != 635:
        raise ValueError("number of basis functions cannot be 0")
    length = find_integer(source, "length")
    data = _after_marker(_tokens(source))
    written: list[str] = []
    if record == 633:
        if nstates == 0:
            raise ValueError("number of states cannot be 0")
        fixlen = nstates * nbasis * (nbasis + 1) // 2 + 2 * nstates * nbasis * nbasis
        fixlen22 = nstates * nbasis * (nbasis + 1) + 2 * nstates * nbasis * nbasis
        callen = fixlen + nstates + 1
        callen22 = fixlen22 + nstates + 1
        if (callen < length and callen22 < length) or (length < fixlen and length < fixlen22):
            raise ValueError("the number of basis functions is not correct")
        skip = length - fixlen if abs(length - callen) < abs(length - callen22) else length - fixlen22
        cursor = skip
        half = abs(length - callen) < abs(length - callen22)
        for state in range(1, nstates + 1):
            if half:
                count = nbasis * (nbasis + 1) // 2
                target = destination / f"pdmAO-{state}.txt"
                _write_triangle(target, data[cursor : cursor + count], nbasis)
                written.append(str(target))
                cursor += count
            else:
                count = nbasis * (nbasis + 1) // 2
                for prefix in ("pdmaAO", "pdmbAO"):
                    target = destination / f"{prefix}-{state}.txt"
                    _write_triangle(target, data[cursor : cursor + count], nbasis)
                    written.append(str(target))
                    cursor += count
        square = nbasis * nbasis
        for state in range(1, nstates + 1):
            for prefix in ("ptdmaAO", "ptdmbAO"):
                target = destination / f"{prefix}-{state}.txt"
                _write_square(target, data[cursor : cursor + square], nbasis)
                written.append(str(target))
                cursor += square
    elif record == 522:
        if length != nbasis * 2:
            raise ValueError("number of basis functions is not correct")
        alpha = destination / "MOenra.txt"
        beta = destination / "MOenrb.txt"
        alpha.write_text("".join(f"{_fortran(token):>20}" for token in data[:nbasis]) + "\n")
        beta.write_text("".join(f"{_fortran(token):>20}" for token in data[nbasis : 2 * nbasis]) + "\n")
        written.extend([str(alpha), str(beta)])
    elif record == 635:
        expected = 12 + 2 * mseek * (noa * nva + nob * nvb) + mseek
        if length != expected:
            raise ValueError("the parameters are not correct")
        cursor = 12
        for kind in ("pxpy", "pxny"):
            for root in range(1, mseek + 1):
                for spin, occupied, virtual in (("a", noa, nva), ("b", nob, nvb)):
                    count = occupied * virtual
                    target = destination / f"{kind}-rt{root}-{spin}.txt"
                    rows = []
                    block = data[cursor : cursor + count]
                    cursor += count
                    flat = 0
                    for _ in range(occupied):
                        rows.append("".join(f"{_fortran(token):>20}" for token in block[flat : flat + virtual]))
                        flat += virtual
                    target.write_text("\n".join(rows) + "\n")
                    written.append(str(target))
        if len(data) - cursor != mseek:
            raise ValueError("warning in reading. Last used elements not correct")
    elif record in SQUARE_NAMES and length == nbasis * nbasis:
        target = destination / SQUARE_NAMES[record]
        _write_square(target, data[: length], nbasis)
        written.append(str(target))
    else:
        expected = nbasis * (nbasis + 1) // 2
        if length != expected:
            raise ValueError("number of basis functions is not correct")
        name = HALF_NAMES.get(record, f"mt-{record}.txt")
        target = destination / name
        _write_triangle(target, data[:expected], nbasis)
        written.append(str(target))
    return {"ok": True, "record": record, "files": written, "length": length}
