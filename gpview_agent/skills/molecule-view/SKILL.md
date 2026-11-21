---
name: molecule-view
description: Show a molecule in a browser, with a 2D plane and a rotatable 3D view. Use when someone wants to see a structure, molecule, geometry, or ball-and-stick model.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, structure, visualization]
    related_skills: [display-structure, cube-preview]
---

# Visualize a molecule

Load this skill when the person wants to see the molecule rather than only its coordinates.

## Steps

1. Call view_molecule with the structure path. xyz, pdb, gjf, a Gaussian log, and fchk are accepted.
2. Report the HTML path, the atom count, and the bond count.
3. Say to open that file in a browser. The same page has a 2D button and a 3D button.
4. Say the 2D picture is the best-fit plane and the 3D picture rotates by dragging.
5. Say the lines are distance cutoffs from covalent radii, not computed bond orders.

## Pitfalls

- A cube or an orbital isosurface is a different view. Use cube_slice for one plane of a cube.
- fchk coordinates are converted from bohr to angstrom before drawing.

## Verification

- The reply includes the HTML path and both views, 2d and 3d.
