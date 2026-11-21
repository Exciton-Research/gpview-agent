"""Symmetric eigenproblems used by the density-matrix and fchk conversions."""

from __future__ import annotations

import math


def transpose(matrix: list[list[float]]) -> list[list[float]]:
    return [list(column) for column in zip(*matrix)]


def matmul(left: list[list[float]], right: list[list[float]]) -> list[list[float]]:
    width = len(right[0])
    return [
        [sum(left[row][k] * right[k][col] for k in range(len(right))) for col in range(width)]
        for row in range(len(left))
    ]


def _jacobi(matrix: list[list[float]]) -> tuple[list[float], list[list[float]]]:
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
    return [work[index][index] for index in range(size)], vectors


def symmetric_sqrt(matrix: list[list[float]]) -> list[list[float]]:
    """S^{1/2} = V diag(sqrt(w)) V^T, the same product AnaDensityMatrix builds with eig_sym."""
    values, vectors = _jacobi(matrix)
    size = len(matrix)
    weights = []
    for value in values:
        if value < 0.0:
            raise ValueError("overlap eigenvalue is negative")
        weights.append(math.sqrt(value))
    scaled = [[vectors[i][k] * weights[k] for k in range(size)] for i in range(size)]
    return matmul(scaled, transpose(vectors))


def eig_sym(matrix: list[list[float]]) -> tuple[list[float], list[list[float]]]:
    """Eigenvalues ascending, eigenvectors as columns. Matches arma::eig_sym(..., "std")."""
    values, vectors = _jacobi(matrix)
    order = sorted(range(len(values)), key=values.__getitem__)
    size = len(values)
    sorted_vectors = [[vectors[row][index] for index in order] for row in range(size)]
    return [values[index] for index in order], sorted_vectors


def svd_std(matrix: list[list[float]]) -> tuple[list[list[float]], list[float], list[list[float]]]:
    """Armadillo svd(U, s, V, A, "std"): A = U diag(s) V^T and s is descending.

    U is rows x rows and V is cols x cols. Columns are singular vectors. For each positive
    singular value, V is flipped when needed so that u^T A v is positive.
    """
    rows = len(matrix)
    cols = len(matrix[0]) if rows else 0
    if rows == 0 or cols == 0:
        raise ValueError("svd of an empty matrix")
    left_values, left = eig_sym(matmul(matrix, transpose(matrix)))
    right_values, right = eig_sym(matmul(transpose(matrix), matrix))
    left_order = sorted(range(rows), key=left_values.__getitem__, reverse=True)
    right_order = sorted(range(cols), key=right_values.__getitem__, reverse=True)
    u_columns = [[left[row][index] for row in range(rows)] for index in left_order]
    v_columns = [[right[row][index] for row in range(cols)] for index in right_order]
    count = min(rows, cols)
    singular = []
    for index in range(count):
        product = sum(
            u_columns[index][row] * matrix[row][col] * v_columns[index][col]
            for row in range(rows)
            for col in range(cols)
        )
        if product < 0.0:
            v_columns[index] = [-item for item in v_columns[index]]
            product = -product
        singular.append(product)
    u_matrix = [[u_columns[col][row] for col in range(rows)] for row in range(rows)]
    v_matrix = [[v_columns[col][row] for col in range(cols)] for row in range(cols)]
    return u_matrix, singular, v_matrix
