---
name: cube-arithmetic
description: Square, scale, add, subtract, or convert bohr and angstrom on scalar Gaussian cubes. Use for cube math and unit conversion.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, cube]
    related_skills: [cube-single, cube-rdg]
---

# Cube arithmetic

Load this skill for square, scale, add, subtract, sum, difference, bohr, or angstrom conversion.

## Steps

1. Call cube_info on each input when the operation is binary or the format is uncertain.
2. Call cube_transform. Operations are square, scale, add, subtract, bohr_to_angstrom, and angstrom_to_bohr.
3. Scale requires factor. Add and subtract require a second cube.
4. Refuse binary operations when the signed grid counts, origin, or axis vectors differ.
5. Report the output path, voxel count, minimum, and maximum.
6. Unit conversion uses 0.529177210903 angstrom per bohr, leaves scalar values unchanged and updates grid-count signs: positive for bohr, negative for angstrom. Converting to the existing units leaves the geometry unchanged.

## Pitfalls

- Square of an orbital is the pointwise product, not a normalized electron density.
- Subtraction is the first cube minus the second.
- The manual says the two-cube operation was not fully optimized.

## Verification

- Voxel count is unchanged.
- Adding a cube to an all-zero field on the same grid reproduces the first cube within 1e-8 of the written format.
