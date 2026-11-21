# GPView analysis agent

This is a local agent for the analyses in the GPView 1.2 manual. An orchestrator reads the request, delegates it to one specialist, loads that specialist's skill, and runs the data-transform tools.

The specialists are structure, animation, cube, spectra, wavefunction, and density. Each skill lists the steps, the pitfalls, and how to check the result. The skills follow the Hermes skill layout so they can be copied into a Hermes skills directory later.

## Run

Install it once, from this directory:

```sh
pip install -e .
```

Then the `gpview` command is on your PATH. With no arguments it opens a session. A quoted request runs once and exits.

```sh
gpview
gpview --list-skills
gpview "square this orbital cube" orbital.cube --output density.cube
gpview "reduced density gradient" gradient.cube density.cube --output rdg.cube
gpview "broaden the DOS" energies.txt --sigma 0.2 --output dos.txt
gpview "bond length" trajectory.xyz --atom1 1 --atom2 2
gpview "NA-ESMD populations" /path/to/trajectory-directory
gpview "Mayer bond order" alpha.txt overlap.txt --blocks 2,2,5
gpview "charge transfer numbers" tdm.txt --blocks 2,2,5
```

Inside the session, the same words work without the `gpview` prefix. `/skills`, `/agents`, `/help`, and `/quit` are the session commands. A word that names a file or directory is an input. The remaining words are the request.

Python 3.9 or later is enough. The tools use the standard library. `python3 -m gpview_agent` is the same program.

## What the tools compute

- Coordinates from xyz, Gaussian gjf, pdb, and a Gaussian log orientation block.
- Xyz frame counts and a bond-length series.
- A summary of one NA-ESMD directory: `gpv_geom_ang.xyz`, `gpv_en.txt`, `gpv_popu.txt`, `gpv_nact_plot.txt`, and `gpv_prob.txt`.
- Scalar cube inspection, square, scale, add, subtract, bohr/angstrom conversion, and reduced density gradient.
- Gaussian or Lorentzian broadening with the GPView 1000-point formula.
- fchk section lists, wfx counts, and text rwf-dump record numbers.
- Mayer bond orders and atom-blocked charge-transfer numbers.

## What the tools do not compute

The wavefunction tools read fchk sections, write coordinates and Mulliken charges, expand an fchk into a wfx, build restricted natural orbitals, natural difference orbitals, and natural transition orbitals, extract text rwfdump records, and evaluate a wfx file. Cube jobs include orbital, closed-shell density, alpha, beta, total, and spin density, gradient, Laplacian, hole, particle, transition, attachment, and detachment. The unrestricted natural-orbital, NTO, and NDO twins are not converted. NAMD is out of scope. The viewer does not open FLTK or VTK windows.

Restricted open-shell wavefunctions stay unsupported, matching the GPView 1.2 manual.
