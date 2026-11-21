---
name: cube-rdg
description: Compute the reduced density gradient from a gradient-norm cube and a density cube. Use for RDG or NCI analysis.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, cube, rdg]
    related_skills: [cube-arithmetic]
---

# Reduced density gradient

Load this skill for RDG or a noncovalent-interaction grid. GPView's menu entry for this window is commented out, but the calculation is in the source.

## Steps

1. Take the first cube as the gradient norm and the second cube as the density.
2. Call cube_info on both. Stop if the grids differ.
3. Call cube_rdg. The value at each voxel is 0.16162045967399552 times the gradient divided by the absolute density to the power 4/3.
4. Report the output range. A zero density voxel stops the tool.
5. Say the scatter plot of RDG against density is not drawn.

## Pitfalls

- Swapping the two cubes changes the number. Do not guess which file is the gradient.
- The constant is the one in WriteG09Cube.cpp, from the Wu, Chaudret, Hu, and Yang JCTC 2013 form used by GPView.

## Verification

- A uniform gradient of 1 and a uniform density of 1 produce 0.16162045967399552 at every voxel.
