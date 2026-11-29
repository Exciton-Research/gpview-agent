---
name: wfx-grids
description: Create a requested orbital or density cube from FCHK or WFX through the shared GPView desktop pipeline.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, wavefunction, wfx, cube]
    related_skills: [fchk-wavefunction, cube-single]
---

# wfx to cube

Load this skill for a wfx file or a request to build an orbital, density, hole, particle, transition, attachment, detachment, gradient, or Laplacian cube.

## Steps

1. Call wfx_to_cube for FCHK or WFX. FCHK conversion is automatic, preserving alpha/beta coefficients. For an unrestricted total density choose density-total. Jobs include orbital, density, gradient-norm, laplacian, hole-particle, transition, attachment and detachment, plus spin suffixes.
2. Report nuclei, electrons, charge, multiplicity, occupied orbitals, primitives, and the primitive type numbers that are present.
3. Name the GPView job the user asked for. The manual jobs are molecular orbitals, total SCF density, natural transition orbitals, hole and particle and transition densities, natural orbitals and natural difference orbitals from total CI density or total rho CI density, detachment and attachment densities, gradient norm, and Laplacian.
4. Write the cube for orbital, density, gradient-norm, laplacian, hole-particle, transition, attachment, and detachment. Alpha, beta, total, and spin variants use a job suffix such as hole-full-beta or attachment-alpha.
5. If the user already has a cube, hand the path to the cube agent.
6. A local.lpar file in the output directory changes the box. One x y z line is a center. Several lines set the center to their mean and the bounds to their min and max.

## Pitfalls

- Primitive type numbers follow the wfx convention. Do not renumber them.
- Closed shell and unrestricted only. Restricted open shell is unavailable.
- NumPy batching is the default. The scalar engine is an independent execution path for numerical comparisons.

## Verification

- The reply names the cube path, the grid counts, and the job.
- Primitive types, when present, are integers taken from the Primitive Types section.
