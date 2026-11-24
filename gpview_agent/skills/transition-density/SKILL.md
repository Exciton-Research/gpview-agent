---
name: transition-density
description: Contract a transition-density matrix into atom charge-transfer numbers. Use for CTNM, charge transfer, or contracted transition density.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, density, transition]
    related_skills: [contour-matrix, fchk-wavefunction]
---

# Transition density matrices

Load this skill for charge-transfer number matrices or a contracted transition density.

## Steps

1. Require the transition-density file and --blocks, the basis functions on each atom in order. For charge-transfer numbers, require an AO overlap matrix too, supplied as a second input or --overlap.
2. Call charge_transfer_numbers. The default charge-transfer mode reduces (T @ S) * (S @ T) into atom blocks. sctnm takes sqrt(abs(CTNM)) and keeps heavy atoms; provide atomic_numbers for this or heavy=true. For unweighted contractions, square sums the squares in each atom block, absolute sums absolute values, rms takes the square root of that sum of squares, and diagonal sums absolute AO diagonal values on an atom's own diagonal and uses rms between atoms.
3. Report the atom-by-atom matrix and the sum of all elements.
4. The four unweighted modes are the contractions in anatrdn. square is choice 3, absolute is choice 4, rms is choice 2, and diagonal is choice 1. Charge-transfer and sctnm use the shared AnaDensityMatrix convention.
5. A color map of the contracted matrix is the contour view. This tool writes the matrix and does not draw it.

## Pitfalls

- Without the shell-to-atom blocks, an AO matrix must not be called a charge-transfer matrix.
- Restricted open shell is marked unavailable in the GPView 1.2 manual.

## Verification

- The contracted matrix is square and its dimension equals the number of blocks.
- For square or absolute mode, the contracted sum equals the sum of squares or absolute values of the input. Charge-transfer mode uses overlap-weighted products.
