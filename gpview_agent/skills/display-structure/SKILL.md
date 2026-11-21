---
name: display-structure
description: Read coordinates from Gaussian gjf or log, xyz, pdb, and the other input formats GPView opens. Use for molecular structure display, not for cubes or trajectories.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, structure]
    related_skills: [animate-xyz]
---

# Display molecular structures

Load this skill when the user wants the geometry GPView shows from a structure file.

## Steps

1. Call classify_file and confirm the kind is gaussian-input, gaussian-log, xyz, or pdb.
2. Call read_structure. Report atom count and the first and last coordinates.
3. Tell the user the desktop viewer would open three windows: console, FLTK controls, and the VTK window.
4. State the representation choices GPView offers: ball-and-stick, liquorice, VDW spheres, and fast. PDB also offers ribbon, sphere-and-tube, and point-and-line.
5. For a Gaussian log, say that SCF energy and Mulliken charges are separate views. This tool returns the orientation coordinates only.
6. Do not invent bonds. GPView infers them in the viewer.

## Pitfalls

- GAMESS, MOPAC, Mopro, NWChem, and Q-Chem inputs are recognized by extension only. Coordinate parsing for those formats is not in this tool.
- A Gaussian log without Standard orientation or Input orientation cannot be read.

## Verification

- natoms matches the number of coordinate rows.
- Indexes in the report start at 1.
