---
name: dos-spectrum
description: Broaden a list of energies with the GPView Gaussian or Lorentzian sum. Use for density of states, spectrum, or oscillator-strength plots.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, spectra]
    related_skills: [fchk-wavefunction]
---

# Density of states and spectrum

Load this skill for DOS, a spectrum, Lorentzian or Gaussian broadening, or a line shape from orbital energies.

## Steps

1. DOS inputs contain energies with unit weights. For a spectrum, use energy and oscillator strength per row, or a Gaussian excited-state log, and set spectrum=true in the tool call.
2. Call broaden_spectrum. Default kind is gaussian. Use lorentzian when the user asks.
3. Default sigma is 0.01 unless the user sets one. Nonpositive and nonfinite widths raise an error, matching the shared GPView backend.
4. The grid is 1000 points. The ends are min - span*sigma - 0.1 and max + span*sigma + 0.1, and the sample index is divided by 1000.
5. Normalize only when the user asks. Normalization divides by the maximum of the curve.
6. Write the two-column curve and report its maximum.

## Pitfalls

- The Lorentzian is sigma^2 / ((x-e)^2 + sigma^2). GPView does not divide by pi. Do not "correct" it.
- Spectrum requests use oscillator strengths as weights; DOS requests use unit weights.

## Verification

- The output has 1000 rows.
- Every y value is positive for a positive sigma and a nonempty energy list.
