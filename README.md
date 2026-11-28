# GPView analysis agent

GPView is a terminal agent for wave function analysis and visualization. You describe a wavefunction, cube, spectrum, or structure job in ordinary language. You choose GPT or Claude and add your own API key. The model calls the analysis tools, draws a cube slice when you want to see one, and uses bash on this Linux or Mac machine the way Codex and Claude Code do.

The tools cover structure, animation, cubes, spectra, wavefunctions, and density matrices. Each skill lists the steps the model should follow.

## Run

Install it once, from this directory:

```sh
python -m pip install -e ../gpview -e .
```

Then the `gpview` command is on your PATH. Add your own key. The program does not ship with one.

```sh
gpview --add-key gpt
gpview --add-key claude
export OPENAI_API_KEY=...
export ANTHROPIC_API_KEY=...
export GPVIEW_PROVIDER=gpt
export GPVIEW_MODEL=gpt-6.2-sol
```

Keys typed with `--add-key` or `/key` are stored in `~/.config/gpview/config.json` and are not printed back. `/provider gpt` or `/provider claude` switches the API. `/model NAME` changes the model. GPT-6 tool calls go to the Responses API, which is what `gpt-6.2-sol` and `gpt-6.1-sol` require. A local OpenAI-compatible server can set `GPVIEW_BASE_URL` and omit the key.

With no arguments, `gpview` opens a session. Type `/` to list commands: the agents, `/answer`, `/plan`, `/act`, `/fix`, `/model`, and `/effort`. `?` explains how a request is routed. A quoted request runs once.

`gpview gateway setup` saves Slack the way a messaging gateway does. `gpview gateway` answers direct messages, mentions, and a local inbox. `gpview gateway install` keeps that process running after the terminal closes.

```sh
gpview
gpview "what is the charge and basis size" molecule.fchk
gpview "build the alpha density cube" job.wfx
gpview "square this orbital cube" orbital.cube --output density.cube
gpview "Mayer bond order" alpha.txt overlap.txt --blocks 2,2,5
```

Inside the chat, talk the same way. A word that names a file is an input. Type `/model` and press Enter to list models, then pick one. The key prompt comes after that choice, and the input stays hidden. `/key` and `/provider` change it later. The model uses bash to look at this computer: the working directory persists, and there is no graphical desktop. Until a key is connected, a one-shot request falls back to keyword routing.

Python 3.10 or later is required. The agent depends on `gpview>=0.2.1,<0.3`, which supplies the shared NumPy/SciPy calculation backend. The command above installs both sibling checkouts for development. For a packaged installation, install matching GPView and agent wheels together. VTK and Matplotlib are optional for the separate desktop viewer and are not needed by the agent. `python3 -m gpview_agent` is the same program.

`gpview` starts this agent, `gpview-analyze` runs the calculation CLI, and `gpview-view` opens the optional desktop views. Both interfaces use the same FCHK/WFX conversions, NO/NDO/NTO routines, LAPACK eigensolvers, WFX grid evaluation, RWF extraction, density-matrix reductions, cube parser, unit constant and spectral kernels. The old `gpview_agent.fchk_wfx`, `wfx_eval`, `angular`, `rwf`, `linalg` and `cubeio` imports remain compatibility adapters.

Charge-transfer numbers default to the overlap-weighted `(T @ S) * (S @ T)` formula. Supply an overlap matrix as the second input or with `--overlap`. Use `--mode square`, `rms`, `absolute` or `diagonal` for unweighted contractions. `--heavy` and `--mode sctnm` also require `--atomic-numbers 6,1,...`, one number per atom block. Mayer, Wiberg and Mulliken tools share the core's spin-density scaling and all honor an output path. An omitted beta matrix means zero beta density; pass both spin matrices to compare with FCHK-derived bond orders.

Spectral broadening defaults to sigma 0.01 in both interfaces; nonpositive or nonfinite widths are errors. Spectrum requests use oscillator strengths, while DOS requests use unit weights. Cube readers select a one-based field from interleaved orbital cubes (the agent tools accept `field`, default 1). Positive grid counts mean bohr and negative counts mean angstrom. Unit conversion updates both coordinates and count signs, using 0.529177210903 angstrom per bohr.

## What the tools compute

- Coordinates from xyz, Gaussian gjf, pdb, and a Gaussian log orientation block.
- Xyz frame counts and a bond-length series.
- Scalar cube inspection, square, scale, add, subtract, bohr/angstrom conversion, and reduced density gradient.
- Gaussian or Lorentzian broadening with the GPView 1000-point formula and spectrum oscillator strengths.
- fchk section lists, wfx counts, and text rwf-dump record numbers.
- Mayer bond orders and atom-blocked charge-transfer numbers.

XYZ inputs accept blank frame comments and Fortran `D` coordinate exponents. Malformed, truncated, or nonfinite coordinate records are rejected before a trajectory output is written.

## Wavefunction calculations and limits

The wavefunction tools read fchk sections, write coordinates and Mulliken charges, and expand an fchk into a wfx. Natural orbitals, natural difference orbitals, and natural transition orbitals are built for both restricted and unrestricted wavefunctions. Cube jobs include orbital density, the closed-shell density, and alpha, beta, total, and spin density, plus the gradient, Laplacian, hole, particle, transition, attachment, and detachment, including the alpha, beta, total, and spin forms of those last five. Text rwfdump records are extracted and a wfx file can be evaluated on a grid. The picture is a browser page. It does not open FLTK or VTK windows.

A request to create a Gaussian job writes `experiments/<name>.gjf` and runs it. The input keeps `%chk=experiments/<name>.chk` and `FormCheck`, so the checkpoint and `experiments/<name>.fchk` stay. Record 633 is `rwfdump experiments/<name>.chk logs/<name>_633.txt 633R`. The program output is always `logs/<name>.log`. When Gaussian is not installed, that log says so and still records those commands.

Restricted open-shell wavefunctions stay unsupported, matching the GPView 1.2 manual. NAMD and NA-ESMD are not part of GPView.

The preceding NAMD exclusion applies to this agent. The separate `gpview-view` frontend supports legacy trajectory and NAMD visualization. FCHK-to-WFX conversion supports Cartesian s, p, sp, d and f shells; spherical 5d/7f and higher shells are rejected explicitly. The calculation conventions and intentional C++ compatibility behavior are documented in [the core README](../gpview/README.md).

From this directory, run `python -m unittest discover -s tests -v`. The consistency tests compare the agent with `gpview-analyze` and the core API on the same inputs, including nonorthogonal overlap, mixed MO coefficients, distinct spin blocks and weighted spectra.

The core wheel includes independent PySCF reference data for H2, water and unrestricted OH. Agent regression tests check these real-molecule conversions and bond orders. For local installed-package verification, the core's `ci/run_unit_tests.py` and `ci/check_wheels.py` scripts test both installed packages and exercise complete FCHK → analysis → cube → browser-preview workflows. The optional `ci/check_previews.mjs` script checks the generated pages in Chromium. Reports distinguish sampled cube integrals from all-space electron counts.

Development and verification run locally. This repository must not contain `.github/workflows/` or create bot-authored commits. Commit completed changes with the existing Git identity; push directly to `main` only when requested.
