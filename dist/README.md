# GPView Agent 1.4.0 downloads

These are real installation packages committed with the source. Python 3.10 or later is required. The same wheels work on Linux, macOS and Windows; pip supplies the NumPy/SciPy wheels for your platform. No API key, Qt or VTK is required for local analysis.

- [GPView Agent 1.4.0 wheel](https://raw.githubusercontent.com/Exciton-Research/gpview-agent/main/dist/packages/gpview_agent-1.4.0-py3-none-any.whl)
- [Matching GPView 0.2.4 core wheel](https://raw.githubusercontent.com/Exciton-Research/gpview-agent/main/dist/packages/gpview-0.2.4-py3-none-any.whl)
- [Agent source archive](https://raw.githubusercontent.com/Exciton-Research/gpview-agent/main/dist/packages/gpview_agent-1.4.0.tar.gz)
- [SHA-256 checksums](packages/SHA256SUMS)

Download both wheels to the same directory. On Linux or macOS:

```sh
python3 -m venv gpview-env
. gpview-env/bin/activate
python -m pip install ./gpview-0.2.4-py3-none-any.whl ./gpview_agent-1.4.0-py3-none-any.whl
gpview --version
gpview
```

On Windows PowerShell:

```powershell
py -3 -m venv gpview-env
.\gpview-env\Scripts\python.exe -m pip install .\gpview-0.2.4-py3-none-any.whl .\gpview_agent-1.4.0-py3-none-any.whl
.\gpview-env\Scripts\gpview.exe --version
.\gpview-env\Scripts\gpview.exe
```

Existing environments can upgrade by installing both wheels with `python -m pip install --upgrade ...`. An internet connection is needed to obtain NumPy and SciPy unless their platform wheels are already available locally. For an offline installation, download those wheels on a matching platform and use `--no-index --find-links WHEEL_DIRECTORY`.

These packages install the terminal agent and shared calculation CLI. The separate GPView Python desktop installers are in [gpview-python](https://github.com/Exciton-Research/gpview-python/tree/main/dist). See [verification and limitations](../validation/README.md) for the checks actually performed on this agent release.
