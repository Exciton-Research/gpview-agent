# GPView analysis agent

GPView is a terminal agent for wave function analysis and visualization. You describe a wavefunction, cube, spectrum, or structure job in ordinary language. You choose GPT or Claude and add your own API key. The model calls the analysis tools, draws a cube slice when you want to see one, and uses bash on this Linux or Mac machine the way Codex and Claude Code do.

The tools cover structure, animation, cubes, spectra, wavefunctions, and density matrices. Each skill lists the steps the model should follow.

## Run

Install it once, from this directory:

```sh
pip install -e .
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

Python 3.9 or later is enough. The tools use the standard library. `python3 -m gpview_agent` is the same program.

## What the tools compute

- Coordinates from xyz, Gaussian gjf, pdb, and a Gaussian log orientation block.
- Xyz frame counts and a bond-length series.
- Scalar cube inspection, square, scale, add, subtract, bohr/angstrom conversion, and reduced density gradient.
- Gaussian or Lorentzian broadening with the GPView 1000-point formula.
- fchk section lists, wfx counts, and text rwf-dump record numbers.
- Mayer bond orders and atom-blocked charge-transfer numbers.

## What the tools do not compute

The wavefunction tools read fchk sections, write coordinates and Mulliken charges, and expand an fchk into a wfx. Natural orbitals, natural difference orbitals, and natural transition orbitals are built for both restricted and unrestricted wavefunctions. Cube jobs include orbital density, the closed-shell density, and alpha, beta, total, and spin density, plus the gradient, Laplacian, hole, particle, transition, attachment, and detachment, including the alpha, beta, total, and spin forms of those last five. Text rwfdump records are extracted and a wfx file can be evaluated on a grid. The picture is a browser page. It does not open FLTK or VTK windows.

A request to create a Gaussian job writes `experiments/<name>.gjf` and runs it. The input keeps `%chk=experiments/<name>.chk` and `FormCheck`, so the checkpoint and `experiments/<name>.fchk` stay. Record 633 is `rwfdump experiments/<name>.chk logs/<name>_633.txt 633R`. The program output is always `logs/<name>.log`. When Gaussian is not installed, that log says so and still records those commands.

Restricted open-shell wavefunctions stay unsupported, matching the GPView 1.2 manual. NAMD and NA-ESMD are not part of GPView.
