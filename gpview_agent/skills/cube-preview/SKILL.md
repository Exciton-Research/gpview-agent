---
name: cube-preview
description: Draw a cube as a 3D isosurface, or one plane as an SVG heatmap. Use when someone wants to see, preview, visualize, or slice an orbital or density.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, cube, visualization]
    related_skills: [cube-single, wfx-grids]
---

# Visualize a cube

Load this skill when the person wants to see a cube rather than only its minimum and maximum.

## Steps

1. Call view_isosurface with the cube path. The page draws the atoms and a marching-cubes surface. Blue is the positive lobe and red is the negative lobe.
2. Report the HTML path and the isosurface levels. Say the level slider changes the surface.
3. If they ask for a slice, a plane, or xy, xz, or yz, call cube_slice instead. Report the SVG path, the plane, the index, and the value range.
4. Say a slice is one colored plane. The isosurface is the 3D surface.

## Pitfalls

- The cube must contain one scalar field.
- Red is the high end of the slice and blue is the low end.

## Verification

- An isosurface reply includes the HTML path. A slice reply includes the SVG path and the slice minimum and maximum.
