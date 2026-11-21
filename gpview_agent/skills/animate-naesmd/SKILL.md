---
name: animate-naesmd
description: Inspect one GPV-ESMD trajectory directory and summarize energy, population, coupling, hop probability, and geometry files. Use for NA-ESMD or nonadiabatic animation.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, animation, naesmd]
    related_skills: [animate-xyz]
---

# Animate one NA-ESMD trajectory

Load this skill when the input is a directory from GPV-ESMD, or the user asks for populations, nonadiabatic couplings, or hopping probability.

## Steps

1. Call naesmd_report on the directory.
2. Expect these names: gpv_geom_ang.xyz, gpv_en.txt, gpv_popu.txt, gpv_nact_plot.txt, gpv_prob.txt.
3. Report which files are present and which are missing. Do not invent the missing series.
4. For each numeric file, report row count and the min and max of each column. GPView discards the first token on a row and plots the remaining values against frame index times dt.
5. Map the files to the GPView windows: energies to PES, gpv_popu.txt to populations, gpv_nact_plot.txt to nonadiabatic couplings, gpv_prob.txt to hop probability, and the xyz file to the structure animation and bond length.
6. Time axis is frame index times the user's dt. Ask for dt before converting a row index into femtoseconds.

## Pitfalls

- Population and coupling plots in GPView use one fewer row than the geometry frame count. Report the file's own row count.
- This is one trajectory. Average populations are a separate file and are not inferred from a single gpv_popu.txt.

## Verification

- A missing expected file appears in missing.
- Geometry frame count comes from the xyz report, not from the energy row count.
