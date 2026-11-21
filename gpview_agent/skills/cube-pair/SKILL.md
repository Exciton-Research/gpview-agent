---
name: cube-pair
description: Inspect two scalar cubes that GPView would show together, such as HOMO and LUMO or hole and particle. Use for a pair of cubes.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, cube]
    related_skills: [cube-single, cube-arithmetic]
---

# Visualize a pair of cubes

Load this skill for two cubes shown together.

## Steps

1. Call cube_info on each file.
2. Compare atom count, origin, and the three axis vectors.
3. If the grids differ, say they cannot share one GPView pair view without resampling. Do not resample.
4. If the grids match, report both scalar ranges so the user can set the two isovalues.
5. Say the viewer is not launched. GPView draws both isosurfaces in one VTK window.

## Pitfalls

- Pair display is not subtraction. Subtraction is cube-arithmetic.
- The manual notes an unsolved cube-display bug and suggests checking a final cube in another viewer.

## Verification

- Both reports include a voxel count, and those counts are equal when the grids match.
