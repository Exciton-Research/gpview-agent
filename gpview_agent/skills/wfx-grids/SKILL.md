---
name: wfx-grids
description: Read a wfx header and state which GPView cube jobs that file can feed. Use for wfx orbitals, SCF density, hole and particle density, attachment and detachment, gradient, or Laplacian.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, wavefunction, wfx, cube]
    related_skills: [fchk-wavefunction, cube-single]
---

# wfx to cube

Load this skill for a wfx file or a request to build an orbital, density, hole, particle, transition, attachment, detachment, gradient, or Laplacian cube.

## Steps

1. Call wfx_to_cube. Jobs include orbital, density, gradient-norm, laplacian, hole-particle, transition, attachment, and detachment, plus alpha, beta, total, and spin suffixes.
2. Report nuclei, electrons, charge, multiplicity, occupied orbitals, primitives, and the primitive type numbers that are present.
3. Name the GPView job the user asked for. The manual jobs are molecular orbitals, total SCF density, natural transition orbitals, hole and particle and transition densities, natural orbitals and natural difference orbitals from total CI density or total rho CI density, detachment and attachment densities, gradient norm, and Laplacian.
4. Write the cube for orbital, density, gradient-norm, laplacian, hole-particle, transition, attachment, and detachment. Alpha, beta, total, and spin variants use a job suffix such as hole-full-beta or attachment-alpha.
5. If the user already has a cube, hand the path to the cube agent.
6. A local.lpar file in the output directory changes the box. One x y z line is a center. Several lines set the center to their mean and the bounds to their min and max.

## Pitfalls

- Primitive type numbers follow the wfx convention. Do not renumber them.
- Closed shell and unrestricted only. Restricted open shell is unavailable.
- The manual says to check a finished cube in another viewer because of an unsolved GPView display bug.

## Verification

- The reply names the cube path, the grid counts, and the job.
- Primitive types, when present, are integers taken from the Primitive Types section.
