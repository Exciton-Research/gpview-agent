---
name: contour-matrix
description: Summarize a numeric matrix and compute Mayer bond orders from density and overlap. Use for matrix color maps, contours, and Mayer bond orders.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, density, matrix]
    related_skills: [transition-density]
---

# Matrix contours and Mayer bond orders

Load this skill for a matrix color map, a contour plot, or Mayer bond orders.

## Steps

1. For a single matrix with no basis blocks, call series_summary and report the shape and the column ranges. Say GPView would draw this as a contour or color map.
2. For Mayer bond orders, require the alpha density, the overlap, and --blocks with basis functions per atom. Beta is optional.
3. Call mayer_bond_order. Overlap may be a full matrix or a lower triangle. The tool symmetrizes a lower triangle.
4. If the alpha (0,0) element is within 0.0001 of twice the beta (0,0) element, alpha is halved before the product. That is the GPView closed-shell check.
5. Bond order between atoms i and j is twice the sum of Pa(mu,nu)*Pa(nu,mu) and the same term for beta, over basis functions on those atoms.
6. Write pairs whose order is at least 1e-8. Wiberg orders need a Löwdin step and are not computed by this tool.

## Pitfalls

- Blocks must sum to the matrix dimension.
- Atom labels in the output are 1-based positions in the block list, not element symbols.

## Verification

- A diagonal closed-shell case with zero inter-atom products writes no bonds.
- natoms equals the number of blocks.
