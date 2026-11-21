# GPView analysis agent

This is a chat for the analyses in the GPView 1.2 manual. You describe a wavefunction, cube, spectrum, or structure job in ordinary language. A model reads that request, calls the analysis tools, and answers with the numbers those tools return.

The tools cover structure, animation, cubes, spectra, wavefunctions, and density matrices. Each skill lists the steps the model should follow.

## Run

Install it once, from this directory:

```sh
pip install -e .
```

Then the `gpview` command is on your PATH. Connect any OpenAI-compatible model. A local server can omit the key.

```sh
export GPVIEW_API_KEY=...
export GPVIEW_MODEL=gpt-4.1
export GPVIEW_BASE_URL=https://api.openai.com/v1
```

The same three values can be stored in `~/.config/gpview/config.json` as `api_key`, `model`, and `base_url`.

With no arguments, `gpview` opens a chat. A quoted request runs once.

```sh
gpview
gpview "what is the charge and basis size" molecule.fchk
gpview "build the alpha density cube" job.wfx
gpview "square this orbital cube" orbital.cube --output density.cube
gpview "Mayer bond order" alpha.txt overlap.txt --blocks 2,2,5
```

Inside the chat, talk the same way. A word that names a file is an input. `/skills`, `/agents`, `/model`, `/clear`, `/help`, and `/quit` are the session commands. Until a model is connected, a one-shot request falls back to keyword routing.

Python 3.9 or later is enough. The tools use the standard library. `python3 -m gpview_agent` is the same program.

## What the tools compute

- Coordinates from xyz, Gaussian gjf, pdb, and a Gaussian log orientation block.
- Xyz frame counts and a bond-length series.
- Scalar cube inspection, square, scale, add, subtract, bohr/angstrom conversion, and reduced density gradient.
- Gaussian or Lorentzian broadening with the GPView 1000-point formula.
- fchk section lists, wfx counts, and text rwf-dump record numbers.
- Mayer bond orders and atom-blocked charge-transfer numbers.

## What the tools do not compute

The wavefunction tools read fchk sections, write coordinates and Mulliken charges, expand an fchk into a wfx, build restricted natural orbitals, natural difference orbitals, and natural transition orbitals, extract text rwfdump records, and evaluate a wfx file. Cube jobs include orbital, closed-shell density, alpha, beta, total, and spin density, gradient, Laplacian, hole, particle, transition, attachment, and detachment. The unrestricted natural-orbital, NTO, and NDO twins are not converted. The viewer does not open FLTK or VTK windows.

Restricted open-shell wavefunctions stay unsupported, matching the GPView 1.2 manual.
