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

1. Require the transition-density file and --blocks, the basis functions on each atom in order.
2. Call charge_transfer_numbers. square sums the squares in each atom block. absolute sums absolute values. rms takes the square root of that sum of squares. diagonal sums absolute values on an atom's own diagonal and uses rms between atoms.
3. Report the atom-by-atom matrix and the sum of all elements.
4. These four modes are the four contractions in anatrdn. square is choice 3, absolute is choice 4, rms is choice 2, and diagonal is choice 1.
5. A color map of the contracted matrix is the contour view. This tool writes the matrix and does not draw it.

## Pitfalls

- Without the shell-to-atom blocks, an AO matrix must not be called a charge-transfer matrix.
- Restricted open shell is marked unavailable in the GPView 1.2 manual.

## Verification

- The contracted matrix is square and its dimension equals the number of blocks.
- Sum of the contracted matrix equals the sum of squares, or the sum of absolute values, of the input.
