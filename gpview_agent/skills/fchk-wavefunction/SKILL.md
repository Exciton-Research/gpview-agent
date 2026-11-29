---
name: fchk-wavefunction
description: Read Gaussian fchk scalars and array sections for MO, NTO, NO, and NDO setup. Use before any orbital or density cube is requested from an fchk file.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, wavefunction, fchk]
    related_skills: [wfx-grids, rwf-extract]
---

# fchk wavefunction interface

Load this skill for an fchk or fch file, molecular orbitals, natural orbitals, natural transition orbitals, or natural difference orbitals.

## Steps

1. Call fchk_summary. Optionally pass a section label to confirm that one array exists.
2. Report charge, multiplicity, atoms, electrons, alpha and beta electrons, and basis functions when those scalars are present.
3. List array sections and their lengths. Typical sections are shell types, primitive exponents, MO coefficients, and density matrices.
4. To write the wfx, call fchk_to_wfx. Restricted closed shell writes one Alpha and Beta set. Unrestricted writes the alpha block and then the beta block. Set unrestricted for separate alpha/beta coefficients. The shared GPView backend supports Cartesian s, p, sp, d and f shells; spherical 5d/7f (shell types -2/-3) and higher shells raise an explicit error.
5. Natural orbitals and natural difference orbitals need the fchk plus overlap.txt. Unrestricted natural orbitals read pdmaAO-k.txt and pdmbAO-k.txt. Unrestricted natural difference orbitals also read denscf-alpha.txt and denscf-beta.txt. Natural transition orbitals from CIS need the X+Y and X-Y matrices. The transition-density path needs ptdmaAO-k.txt and the overlap. For C++ compatibility, unrestricted natural transition orbitals read ptdmaAO-k.txt for both spin branches and use their respective MO coefficients. Say restricted open shell is unavailable.
6. A plain summary does not evaluate a cube. When a cube is requested, call wfx_to_cube directly with the FCHK input; it uses the shared desktop conversion-and-grid plan and returns the intermediate WFX and cube paths.

## Pitfalls

- Eigenvalue order for natural orbitals is reversed by hand in the C++ code. A later cube tool has to copy that convention, not a library default.
- An unknown shell type in the C++ angular code falls through to an s function. Do not repeat that silently.

## Verification

- A requested section is either a scalar value or an array with a count.
- The reply says grid_evaluation is not run.
