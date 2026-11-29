# Agent 1.4.0 verification

Validated on Linux x86_64 with Python 3.14.4, GPView 0.2.4, NumPy 2.5.5 and SciPy 1.18.1. All 63 agent tests passed against installed wheels from outside the checkout, in isolated Python mode. That environment contains no Qt, VTK or Matplotlib. Model/provider and gateway tests use mocks or local test servers; no paid model request or external message was sent.

The suite checks FCHK/WFX conversion, restricted and unrestricted grids, NO/NDO/NTO conventions, spin scaling, bond orders, overlap-weighted charge transfer, spectral kernels, cube units/fields, geometry measurements and malformed-input behavior. H2, water and unrestricted OH use the shared core's independent PySCF reference fixtures. New FCHK density tests compare agent outputs byte for byte with the desktop's headless `analysis_plan` pipeline. This establishes frontend consistency; it is not an additional independent validation of the shared numerical kernel.

On the existing Windows x64 Python 3.14 runtime under Wine 10, 32 scientific, structure, editor and session tests passed. Additional CLI checks covered `--version`, `--help`, a geometry measurement, writing an HTML viewer and a failed input returning exit status 1. This verifies Windows imports after removing the unconditional POSIX terminal dependency. It does not verify native Windows console rendering, native Windows installation or macOS execution.

[The real-terminal report](terminal-1.4.0.json) records offline measurement, plan without execution, bad-option recovery, HTML output, saved job history, cursor editing and clean exit in an 80×24 Linux pseudo-terminal. Unit tests also cover command recall, Unicode widths, split escape sequences, bracketed paste, cancellation and retry. Shell timeout tests verify that delayed child processes cannot create output after a timeout.

## Reproduce

Install the two published wheels into a fresh virtual environment, then run these commands with that environment's Python. Ensure no API key or configured model endpoint is active for the one-shot CLI tests. `GPVIEW_CONFIG` may point to a nonexistent file to ignore a saved configuration.

```sh
python -I -m unittest discover -s /absolute/path/to/gpview-agent/tests -v
python validation/check_terminal.py --python /absolute/path/to/venv/bin/python --output terminal.json
OPENBLAS_NUM_THREADS=1 python -I validation/benchmark_alignment.py --output benchmark.json
```

`check_terminal.py` requires POSIX. It uses a temporary workspace and explicitly clears model credentials and endpoints in the child process.

## Pipeline benchmark

[Raw samples and environment](benchmark-1.4.0.json) include five timed runs after warming each pipeline. Runs alternate order and include FCHK conversion, NumPy grid evaluation and writing the cube. Quality 0 is used, with one OpenBLAS thread. The compared output basenames match because the basename is part of the cube header.

| Molecule | Density | Agent median | Desktop pipeline median | Agent / desktop |
| --- | --- | ---: | ---: | ---: |
| H2 | restricted | 28.82 ms | 28.53 ms | 1.010 |
| Water | restricted | 46.33 ms | 45.73 ms | 1.013 |
| OH | unrestricted total | 50.33 ms | 50.45 ms | 0.997 |

All three cubes were byte identical on every measured run. These short, warm runs measure frontend overhead on this machine. They exclude interpreter startup, model latency and GUI rendering, and do not constitute a new C++ performance comparison. Native macOS and Windows console interaction has not been tested.

## Build the packages locally

```sh
python -m pip install build
python -m build --outdir build/packages
```

The wheel includes registered tools, agent instructions, skills, molecule examples and the HTML viewer template. The source archive also includes tests and these verification scripts. No GitHub workflow is used.
