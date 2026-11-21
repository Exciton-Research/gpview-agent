---
name: molecule-examples
description: Load the built-in example molecules and return browser links for their 2D and 3D views. Use when someone asks to see examples and does not give a file.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, structure, visualization]
    related_skills: [molecule-view]
---

# Show example molecules

Load this skill when the person asks to see examples, example molecules, or a demo structure, and they did not give a file.

## Steps

1. Call show_examples. It loads the built-in molecules and writes one browser page for each.
2. Report the index link and each molecule link exactly as the tool returned them.
3. Say each page has 2D, 3D, and Space. 2D is the best-fit plane. 3D is ball-and-stick. Space is space-filling.
4. Say the links stay available while this gpview session is running.

## Pitfalls

- Do not invent extra example files or extra links.
- A cube or an orbital isosurface is not one of these examples. Use cube_slice for one plane of a cube.
- The lines on the page are distance cutoffs from covalent radii, not computed bond orders.

## Verification

- The reply contains the http links from show_examples, including the index.
