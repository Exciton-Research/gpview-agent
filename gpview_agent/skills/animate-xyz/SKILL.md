---
name: animate-xyz
description: Summarize a multi-frame xyz trajectory and optional bond length. Use for MD animation, bond length, or frame counts.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, animation, xyz]
    related_skills: [animate-naesmd, display-structure]
---

# Animate an xyz trajectory

Load this skill for a multi-frame xyz file, a bond-length series, or an animation the user would play in GPView.

## Steps

1. Call trajectory_report on the xyz path.
2. Report frame count and atoms per frame. Stop if frames disagree.
3. When the user names two atoms, pass atom1 and atom2 as 1-based indexes and write the distance series.
4. Describe the GPView playback controls the numbers correspond to: frame slider, speed, bond setting (single, multi, or none), and video quality (coarse, medium, fine).
5. Say this agent writes the numeric series. It does not encode a movie. GPView's menu says AVI, and the source writes Ogg Theora.

## Pitfalls

- Atom indexes are 1-based, in the order of the xyz frame.
- Distances use the coordinate units of the file. GPView's NA-ESMD geometry file is gpv_geom_ang.xyz, in angstroms.

## Verification

- frames is at least 1 and natoms is constant.
- Bond minimum is less than or equal to the maximum.
