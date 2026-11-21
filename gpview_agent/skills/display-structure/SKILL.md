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
2. When the person wants the coordinates, call read_structure and report the atom count. List coordinates only if they asked for them.
3. When the person wants to see the molecule, call view_molecule and give the HTML path once.
4. The picture is the browser page: 2D, 3D, and Space. Do not describe a desktop viewer.
5. For a Gaussian log, say that SCF energy and Mulliken charges are separate views. This tool returns the orientation coordinates only.
6. Do not invent bonds. The page estimates them from covalent distances.

## Pitfalls

- GAMESS, MOPAC, Mopro, NWChem, and Q-Chem inputs are recognized by extension only. Coordinate parsing for those formats is not in this tool.
- A Gaussian log without Standard orientation or Input orientation cannot be read.

## Verification

- natoms matches the number of coordinate rows.
- Indexes in the report start at 1.
