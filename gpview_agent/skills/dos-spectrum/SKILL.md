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

1. Read a text file with one energy per row. Extra columns are ignored, matching the GPView sum over energies.
2. Call broaden_spectrum. Default kind is gaussian. Use lorentzian when the user asks.
3. Default sigma is 0.2 unless the user sets one. A nonpositive sigma becomes 0.01, as in GPView.
4. The grid is 1000 points. The ends are min - span*sigma - 0.1 and max + span*sigma + 0.1, and the sample index is divided by 1000.
5. Normalize only when the user asks. Normalization divides by the maximum of the curve.
6. Write the two-column curve and report its maximum.

## Pitfalls

- The Lorentzian is sigma^2 / ((x-e)^2 + sigma^2). GPView does not divide by pi. Do not "correct" it.
- Oscillator strengths in a second column are not weights in this GPView routine.

## Verification

- The output has 1000 rows.
- Every y value is positive for a positive sigma and a nonempty energy list.
