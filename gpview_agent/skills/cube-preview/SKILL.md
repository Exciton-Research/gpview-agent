---
name: cube-preview
description: Draw one plane of a Gaussian cube as an SVG heatmap. Use when someone wants to see, preview, visualize, or slice an orbital or density.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, cube, visualization]
    related_skills: [cube-single, wfx-grids]
---

# Visualize one cube plane

Load this skill when the person wants to see a cube rather than only its minimum and maximum.

## Steps

1. Call cube_slice with the cube path. The default plane is xy through the middle of the grid.
2. Report the SVG path, the plane, the index, and the value range.
3. Say the picture is a colored slice, not a 3D isosurface. GPView's desktop view draws the isosurface in VTK.
4. If they name xy, xz, or yz, pass that plane. If they name an index, pass it.

## Pitfalls

- The cube must contain one scalar field.
- Red is the high end of the slice and blue is the low end.

## Verification

- The reply includes the SVG path and the slice minimum and maximum.
