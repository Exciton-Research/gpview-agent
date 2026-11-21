---
name: cube-single
description: Inspect one scalar Gaussian cube before an isosurface would be drawn. Use for a single cube, orbital cube, or density cube.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, cube]
    related_skills: [cube-pair, cube-arithmetic]
---

# Visualize one cube

Load this skill when the user has one cube and wants its grid, range, or isosurface settings.

## Steps

1. Call cube_info.
2. Report atom count, the three grid counts, origin, axis vectors, and the scalar minimum and maximum.
3. State the GPView controls that use those numbers: contour count, isovalue range, opacity, bounding box, surface or wireframe, and an optional cut plane.
4. Say this agent does not draw the isosurface. The numbers are the inputs to that view.
5. Reject a cube with more than one scalar field.

## Pitfalls

- A negative axis count in a Gaussian cube marks angstroms. Report the signed count and do not drop the sign.
- Orbital sign changes inside the grid. The minimum and maximum can have opposite signs.

## Verification

- voxels equals the product of the three absolute grid counts.
