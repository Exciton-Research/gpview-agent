---
name: geometry-measurement
description: Measure ordered atom distances, angles and signed dihedrals with the shared GPView desktop kernel.
version: 1.0.0
---

# Geometry measurements

## Steps

1. Confirm the input and the user's ordered one-based atom indices. Do not guess atom selections.
2. Call measure_structure with atoms and, for an XYZ trajectory, an optional one-based frame index.
3. Report the returned labels in order, distances in angstrom and angles/dihedrals in degrees.
4. Report null angles or dihedrals as undefined because the geometry is degenerate. Do not invent a value.

## Verification

- FCHK, WFX and bohr cube coordinates are converted with the shared GPView constant.
- The calculation uses gpview.measurements.measure; no Qt or VTK installation is needed.
