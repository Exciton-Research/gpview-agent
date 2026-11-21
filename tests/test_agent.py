import math
import tempfile
import unittest
from pathlib import Path

from gpview_agent.cubeio import read_cube
from gpview_agent.loop import run_request
from gpview_agent.skills_loader import load_skills


def _fetch(url: str) -> str:
    import urllib.request

    last = None
    for _ in range(5):
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                return response.read().decode()
        except OSError as exc:
            last = exc
    raise AssertionError(f"could not open {url}: {last}")


def write_cube(path: Path, values: list[float], counts=(1, 1, 2)) -> None:
    nx, ny, nz = counts
    body = [
        "cube",
        "test",
        "    1    0.00000000    0.00000000    0.00000000",
        f"{nx:5d}    1.00000000    0.00000000    0.00000000",
        f"{ny:5d}    0.00000000    1.00000000    0.00000000",
        f"{nz:5d}    0.00000000    0.00000000    1.00000000",
        "    6    6.00000000    0.00000000    0.00000000    0.00000000",
        " ".join(f"{value:.8e}" for value in values),
    ]
    path.write_text("\n".join(body) + "\n")


class AgentTests(unittest.TestCase):
    def test_skills_cover_the_manual_jobs(self):
        names = set(load_skills())
        self.assertTrue(
            {
                "display-structure",
                "animate-xyz",
                "cube-single",
                "cube-pair",
                "cube-arithmetic",
                "cube-rdg",
                "dos-spectrum",
                "contour-matrix",
                "transition-density",
                "rwf-extract",
                "fchk-wavefunction",
                "wfx-grids",
            }
            <= names
        )

    def test_square_routes_to_the_cube_agent(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "orbital.cube"
            output = Path(tmp) / "density.cube"
            write_cube(source, [2.0, -3.0])
            report = run_request("square this orbital cube", [str(source)], {"output": str(output)})
            self.assertEqual(report["specialist"], "cube")
            self.assertEqual(report["skill"], "cube-arithmetic")
            self.assertTrue(report["steps"])
            written = read_cube(output)
            self.assertEqual(written.values[0], 4.0)
            self.assertEqual(written.values[1], 9.0)

    def test_rdg_constant(self):
        with tempfile.TemporaryDirectory() as tmp:
            gradient = Path(tmp) / "grad.cube"
            density = Path(tmp) / "rho.cube"
            output = Path(tmp) / "rdg.cube"
            write_cube(gradient, [1.0, 1.0])
            write_cube(density, [1.0, 1.0])
            report = run_request(
                "reduced density gradient",
                [str(gradient), str(density)],
                {"output": str(output)},
            )
            self.assertEqual(report["skill"], "cube-rdg")
            self.assertAlmostEqual(read_cube(output).values[0], 0.16162045967399552)

    def test_spectrum_has_1000_points(self):
        with tempfile.TemporaryDirectory() as tmp:
            energies = Path(tmp) / "energies.txt"
            output = Path(tmp) / "curve.txt"
            energies.write_text("1.0\n2.0\n")
            report = run_request("broaden the DOS", [str(energies)], {"output": str(output), "sigma": 0.2})
            self.assertEqual(report["specialist"], "spectra")
            self.assertEqual(len(output.read_text().splitlines()), 1000)

    def test_mayer_pair(self):
        with tempfile.TemporaryDirectory() as tmp:
            alpha = Path(tmp) / "alpha.txt"
            overlap = Path(tmp) / "overlap.txt"
            alpha.write_text("0.5 0.5\n0.5 0.5\n")
            overlap.write_text("1 0\n0 1\n")
            report = run_request(
                "Mayer bond order",
                [str(alpha), str(overlap)],
                {"blocks": [1, 1]},
            )
            bonds = report["results"][0]["result"]["bonds"]
            self.assertAlmostEqual(bonds[0]["mayer"], 0.5)

    def test_fchk_and_wfx_do_not_write_a_cube(self):
        with tempfile.TemporaryDirectory() as tmp:
            fchk = Path(tmp) / "job.fchk"
            fchk.write_text(
                "Charge                                     I                0\n"
                "Number of basis functions                  I                2\n"
                "Alpha MO coefficients                      R   N=           4\n"
                "  1.00000000E+00  0.00000000E+00  0.00000000E+00  1.00000000E+00\n"
            )
            report = run_request("natural transition orbitals from this fchk", [str(fchk)])
            result = report["results"][0]["result"]
            self.assertEqual(result["grid_evaluation"], "not run")
            self.assertEqual(result["scalars"]["Charge"], 0)


    def test_wfx_orbital_matches_the_primitive_formula(self):
        from gpview_agent.wfx_eval import Wfx, evaluate_grid, grid_geometry

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "h.wfx"
            path.write_text(
                "<Atomic Numbers>\n1\n</Atomic Numbers>\n"
                "<Nuclear Charges>\n1.0\n</Nuclear Charges>\n"
                "<Nuclear Cartesian Coordinates>\n0.0 0.0 0.0\n</Nuclear Cartesian Coordinates>\n"
                "<Primitive Centers>\n1\n</Primitive Centers>\n"
                "<Primitive Types>\n1\n</Primitive Types>\n"
                "<Primitive Exponents>\n0.0\n</Primitive Exponents>\n"
                "<Molecular Orbital Primitive Coefficients>\n1.0\n</Molecular Orbital Primitive Coefficients>\n"
                "<Molecular Orbital Occupation Numbers>\n2.0\n</Molecular Orbital Occupation Numbers>\n"
                "<Molecular Orbital Energies>\n-0.5\n</Molecular Orbital Energies>\n"
                "<Number of Electrons>\n2\n</Number of Electrons>\n"
                "<Number of Alpha Electrons>\n1\n</Number of Alpha Electrons>\n"
            )
            wfx = Wfx(path)
            values = evaluate_grid(wfx, "orbital", 2, Path(tmp), 1)
            self.assertTrue(all(abs(value - 1.0) < 1.0e-12 for value in values))
            geometry = grid_geometry(wfx, 2, Path(tmp))
            self.assertEqual(geometry["counts"], [40, 40, 40])

    def test_rwf_overlap_triangle(self):
        from gpview_agent.rwf import extract_record

        with tempfile.TemporaryDirectory() as tmp:
            dump = Path(tmp) / "overlap.rwfdump"
            dump.write_text("record 514 length 3 right): 1.0D+00 0.2D+00 1.0D+00\n")
            result = extract_record(str(dump), tmp, 514, 2)
            text = Path(result["files"][0]).read_text()
            self.assertIn("1.0e+00", text)
            self.assertTrue(result["files"][0].endswith("overlap.txt"))

    def test_double_to_int_matches_genfunc(self):
        from gpview_agent.wfx_eval import double_to_int

        self.assertEqual(double_to_int(30.0), 30)
        self.assertEqual(double_to_int(1.6), 2)
        self.assertEqual(double_to_int(1.2), 1)

    def test_norm_and_fchk_shell_expansion(self):
        from gpview_agent.fchk_wfx import fchk_to_wfx, norm_const_un

        norm = norm_const_un(1.0, 0, 0, 0)
        self.assertAlmostEqual(norm, (2.0 / 3.1415926) ** 0.75, places=12)
        with tempfile.TemporaryDirectory() as tmp:
            fchk = Path(tmp) / "job.fchk"
            _write_fchk(fchk, nbasis=1, contraction=0.5)
            wfx = Path(tmp) / "job.wfx"
            result = fchk_to_wfx(str(fchk), str(wfx))
            self.assertEqual(result["primitives"], 1)
            text = wfx.read_text()
            self.assertIn(f"{0.5 * norm:.8e}", text)
            self.assertIn("H1", text)

    def test_natural_orbitals_reverse_and_ndo_does_not(self):
        from gpview_agent.fchk_wfx import natural_difference_orbitals, natural_orbitals, natural_transition_cis

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fchk = root / "job.fchk"
            _write_fchk(fchk, nbasis=2, ci=(4.0, 0.0, 1.0), scf=(0.5, 0.0, 0.0))
            overlap = root / "overlap.txt"
            overlap.write_text("1.0\n0.0 1.0\n")
            natural_orbitals(str(fchk), str(overlap), tmp)
            occupations = _wfx_occupations(root / "state-current-NO-fchk2wfx.wfx")
            self.assertAlmostEqual(occupations[0], 4.0)
            self.assertAlmostEqual(occupations[1], 1.0)
            ndo = root / "ndo.fchk"
            _write_fchk(ndo, nbasis=2, ci=(0.2, 0.0, 0.0), scf=(0.5, 0.0, 0.0))
            natural_difference_orbitals(str(ndo), str(overlap), tmp, keyword="diff")
            difference = _wfx_occupations(root / "diff-NDO-fchk2wfx.wfx")
            self.assertAlmostEqual(difference[0], -0.3)
            self.assertAlmostEqual(difference[1], 0.0)
            (root / "xpy.txt").write_text("0.5\n")
            (root / "xny.txt").write_text("0.5\n")
            natural_transition_cis(str(fchk), str(root / "xpy.txt"), str(root / "xny.txt"), tmp)
            nto = _wfx_occupations(root / "state1-NTO-fchk2wfx.wfx")
            self.assertAlmostEqual(nto[0], 0.5 * math.sqrt(2.0))
            self.assertAlmostEqual(nto[1], 0.5 * math.sqrt(2.0))
            beta = "Beta MO coefficients R N= 4\n1.0 0.0 0.0 1.0\nBeta Orbital Energies R N= 2\n-0.4 -0.2\n"
            fchk.write_text(fchk.read_text() + beta)
            (root / "pdmaAO-1.txt").write_text("4\n0 1\n")
            (root / "pdmbAO-1.txt").write_text("1\n0 3\n")
            natural_orbitals(str(fchk), str(overlap), tmp, mode="unrestricted")
            unrestricted = _wfx_occupations(root / "state1-NO-fchk2wfx.wfx")
            self.assertAlmostEqual(unrestricted[0], 8.0)
            self.assertAlmostEqual(unrestricted[1], 2.0)
            self.assertAlmostEqual(unrestricted[2], 6.0)
            self.assertAlmostEqual(unrestricted[3], 2.0)

    def test_negative_atom_count_cube_and_fchk_bond_order(self):
        from gpview_agent.tools.molecule import RADII, view_molecule

        self.assertEqual(RADII["CL"], 0.99)
        self.assertEqual(RADII["BR"], 1.14)
        self.assertEqual(RADII["I"], 1.33)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cube = root / "signed.cube"
            cube.write_text(
                "cube\nGPView\n   -1    0.000000    0.000000    0.000000\n"
                "    1    1.000000    0.000000    0.000000\n"
                "    1    0.000000    1.000000    0.000000\n"
                "    1    0.000000    0.000000    1.000000\n"
                "    1    1.000000    0.000000    0.000000    0.000000\n"
                "    1    7\n"
                "  1.50000e+00\n"
            )
            loaded = read_cube(cube)
            self.assertEqual(loaded.natoms, 1)
            self.assertEqual(loaded.values, [1.5])
            fchk = root / "pair.fchk"
            fchk.write_text(
                "\n".join(
                    [
                        "pair",
                        "Number of atoms I 2",
                        "Charge I 0",
                        "Multiplicity I 1",
                        "Number of electrons I 2",
                        "Number of alpha electrons I 1",
                        "Number of beta electrons I 1",
                        "Number of basis functions I 2",
                        "Atomic numbers I N= 2",
                        "1 1",
                        "Nuclear charges R N= 2",
                        "1.0 1.0",
                        "Current cartesian coordinates R N= 6",
                        "0.0 0.0 0.0 20.0 0.0 0.0",
                        "Shell types I N= 2",
                        "0 0",
                        "Number of primitives per shell I N= 2",
                        "1 1",
                        "Shell to atom map I N= 2",
                        "1 2",
                        "Primitive exponents R N= 2",
                        "1.0 1.0",
                        "Contraction coefficients R N= 2",
                        "1.0 1.0",
                        "Total SCF Density R N= 3",
                        "1.0 0.5 1.0",
                        "Overlap Matrix R N= 3",
                        "1.0 0.0 1.0",
                    ]
                )
                + "\n"
            )
            page = Path(view_molecule({"path": str(fchk), "output": str(root / "pair.html")})["output"])
            self.assertEqual(page.read_text().count('"bonds": [[0, 1, 1]]'), 1)
            matrix = root / "tdm.txt"
            matrix.write_text("1 2\n3 4\n")
            from gpview_agent.tools.wavefunction import charge_transfer_numbers

            diagonal = charge_transfer_numbers({"path": str(matrix), "blocks": [2], "mode": "diagonal"})
            self.assertAlmostEqual(diagonal["matrix"][0][0], 5.0)
            rms = charge_transfer_numbers({"path": str(matrix), "blocks": [2], "mode": "rms"})
            self.assertAlmostEqual(rms["matrix"][0][0], math.sqrt(30.0))

    def test_unrestricted_density_channels(self):
        from gpview_agent.wfx_eval import Wfx, _voxel

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "spin.wfx"
            path.write_text(
                "<Atomic Numbers>\n1\n</Atomic Numbers>\n"
                "<Nuclear Charges>\n1.0\n</Nuclear Charges>\n"
                "<Nuclear Cartesian Coordinates>\n0.0 0.0 0.0\n</Nuclear Cartesian Coordinates>\n"
                "<Primitive Centers>\n1\n</Primitive Centers>\n"
                "<Primitive Types>\n1\n</Primitive Types>\n"
                "<Primitive Exponents>\n0.0\n</Primitive Exponents>\n"
                "<Number of Electrons>\n2\n</Number of Electrons>\n"
                "<Number of Alpha Electrons>\n1\n</Number of Alpha Electrons>\n"
                "<Number of Beta Electrons>\n1\n</Number of Beta Electrons>\n"
                "<Number of Occupied Molecular Orbitals>\n1\n</Number of Occupied Molecular Orbitals>\n"
                "<Molecular Orbital Occupation Numbers>\n2.0\n0.0\n</Molecular Orbital Occupation Numbers>\n"
                "<Molecular Orbital Energies>\n-0.2\n0.4\n</Molecular Orbital Energies>\n"
                "<Molecular Orbital Primitive Coefficients>\n1.0\n0.0\n</Molecular Orbital Primitive Coefficients>\n"
            )
            wfx = Wfx(path)
            amplitudes = {"value": [1.0], "dx": [1.0], "dy": [0.0], "dz": [0.0], "dxx": [0.0], "dyy": [0.0], "dzz": [0.0]}
            self.assertAlmostEqual(_voxel(wfx, "density-spin", amplitudes, 1, 1, 1, 0), 2.0)
            self.assertAlmostEqual(_voxel(wfx, "detachment", amplitudes, 1, 1, 1, 0), -0.2)
            wfx.occupations = [3.0, 9.0]
            wfx.coefficients = [0.0, 5.0]
            self.assertAlmostEqual(_voxel(wfx, "gradient-beta", amplitudes, 1, 1, 1, 0), 150.0)
            wfx.alpha_electrons = 1
            wfx.energies = [0.5, 0.5]
            wfx.coefficients = [1.0, 3.0]
            self.assertAlmostEqual(_voxel(wfx, "hole-full", amplitudes, 1, 1, 1, 0), -0.25)
            self.assertAlmostEqual(_voxel(wfx, "particle-full", amplitudes, 1, 1, 1, 0), 2.25)
            self.assertAlmostEqual(_voxel(wfx, "transition-full", amplitudes, 1, 1, 1, 0), 1.5)
            self.assertAlmostEqual(_voxel(wfx, "hole-full-beta", amplitudes, 1, 1, 1, 0), -2.25)
            self.assertAlmostEqual(_voxel(wfx, "hole-full-total", amplitudes, 1, 1, 1, 0), -2.5)
            self.assertAlmostEqual(_voxel(wfx, "hole-full-spin", amplitudes, 1, 1, 1, 0), 2.0)

    def test_cli_parses_a_request_and_lists_skills(self):
        import io
        from contextlib import redirect_stdout

        from gpview_agent.__main__ import main, parse_request

        with tempfile.TemporaryDirectory() as tmp:
            cube = Path(tmp) / "orbital.cub"
            cube.write_text("x")
            parsed = parse_request(f"square this cube {cube} --output {tmp}/out.cub")
        self.assertEqual(parsed["message"], "square this cube")
        self.assertTrue(parsed["paths"][0].endswith("orbital.cub"))
        self.assertTrue(parsed["options"]["output"].endswith("out.cub"))
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(["--list-skills"])
        self.assertEqual(code, 0)
        self.assertIn("wfx-grids", buffer.getvalue())
        self.assertIn("fchk-wavefunction", buffer.getvalue())

    def test_chat_uses_a_model_to_call_a_tool(self):
        import json
        import os
        from unittest.mock import patch

        from gpview_agent.chat import converse, load_settings

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "note.txt"
            path.write_text("hello")

            def complete(messages, tools):
                if not any(item["role"] == "tool" for item in messages):
                    names = {tool["function"]["name"] for tool in tools}
                    self.assertIn("classify_file", names)
                    return {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call-1",
                                "type": "function",
                                "function": {
                                    "name": "classify_file",
                                    "arguments": json.dumps({"path": str(path)}),
                                },
                            }
                        ],
                    }
                return {"role": "assistant", "content": "This is a text file."}

            outcome = converse([{"role": "user", "content": "what kind of file is this?"}], complete)
        self.assertEqual(outcome["reply"], "This is a text file.")
        self.assertEqual(outcome["results"][0]["result"]["kind"], "text")
        with patch.dict(
            os.environ,
            {
                "GPVIEW_API_KEY": "secret",
                "GPVIEW_MODEL": "demo",
                "GPVIEW_BASE_URL": "http://localhost:9/v1",
                "GPVIEW_PROVIDER": "gpt",
                "GPVIEW_CONFIG": str(path.with_name("missing.json")),
            },
        ):
            settings = load_settings("other-model")
        self.assertTrue(settings.ready)
        self.assertEqual(settings.model, "other-model")
        self.assertEqual(settings.provider, "gpt")
        self.assertNotIn("secret", settings.base_url)
        from gpview_agent.chat import setup_hint

        self.assertEqual(setup_hint(settings), "gpt  other-model  ready")
        from gpview_agent.screen import render_frame

        welcome = render_frame(
            width=80,
            height=24,
            version="1.2.0",
            directory="~/legacy-GPView",
            model="gpt-6.2-sol",
            state="ready",
            transcript=[],
        )
        joined = "\n".join(welcome)
        self.assertIn("GPView  1.2.0", joined)
        self.assertIn("wave function analysis and visualization", joined)
        self.assertIn("gpt-6.2-sol medium  ready", joined)
        menu = render_frame(
            width=80,
            height=24,
            version="1.2.0",
            directory="~/legacy-GPView",
            model="gpt-6.2-sol",
            state="ready",
            transcript=[],
            composer="/mod",
            menu=[("/model", "choose the model")],
            menu_index=0,
        )
        self.assertIn("/model", "\n".join(menu))
        self.assertIn("choose the model", "\n".join(menu))
        from gpview_agent.screen import ENTER_SCREEN, _sequences, transcript_window

        self.assertIn("1007", ENTER_SCREEN)
        self.assertNotIn("1000", ENTER_SCREEN)
        self.assertNotIn("1006", ENTER_SCREEN)
        self.assertEqual(_sequences("\x1b[A\x1b[A\x1b[B"), ["\x1b[A", "\x1b[A", "\x1b[B"])

        long = "alpha " * 30
        window, offset = transcript_window([long, "END"], width=20, height=3, scroll=0)
        self.assertEqual(window[-1], "END")
        self.assertTrue(all(len(line) <= 18 for line in window))
        earlier, offset = transcript_window([f"line {index}" for index in range(20)], width=40, height=4, scroll=6)
        self.assertEqual(offset, 6)
        self.assertEqual(earlier[-1], "line 13")
        from gpview_agent.commands import matching_commands
        from gpview_agent.intent import choose_agent, classify_intent

        self.assertEqual(matching_commands("/mod")[0][0], "/model")
        self.assertTrue(any(name == "/wavefunction" for name, _text in matching_commands("/wave")))
        self.assertEqual(classify_intent("how to analyze wavefunction", []), "answer")
        self.assertEqual(classify_intent("can you create a h2o opt gaussian", []), "act")
        self.assertEqual(classify_intent("it is not in the file", []), "fix")
        from gpview_agent.__main__ import _tool_text

        shown = _tool_text(
            "read_structure",
            {"ok": True, "natoms": 3, "kind": "gaussian-input", "path": "water_opt.gjf", "atoms": [{"symbol": "O", "x": 0, "y": 0, "z": 0}]},
        )
        self.assertIn("natoms: 3", shown)
        self.assertNotIn("symbol", shown)
        self.assertEqual(classify_intent("run NAMD on this trajectory", ["job.xyz"]), "answer")
        self.assertEqual(classify_intent("start the NA-ESMD", []), "answer")
        from gpview_agent.loop import plan
        from gpview_agent.registry import ToolError
        from gpview_agent.tools.computer import bash

        self.assertEqual(plan("run NA-ESMD", ["traj.xyz"], {}), [])
        with self.assertRaises(ToolError):
            bash({"command": "namd2 job.conf"})
        self.assertEqual(classify_intent("plan the cube work", []), "plan")
        self.assertEqual(classify_intent("square this cube", ["orbital.cube"]), "act")
        self.assertEqual(classify_intent("retry that", []), "fix")
        self.assertEqual(choose_agent("how to analyze wavefunction", [], None), "wavefunction")
        self.assertIn("~/legacy-GPView", joined)
        talking = render_frame(
            width=80,
            height=24,
            version="1.2.0",
            directory="~/legacy-GPView",
            model="gpt-6.2-sol",
            state="working",
            transcript=["\x01how to analyze a wavefunction"],
        )
        self.assertIn("how to analyze a wavefunction", "\n".join(talking))
        self.assertTrue(any(line.startswith("\x01") for line in talking))
        self.assertNotIn("wave function analysis and visualization", "\n".join(talking))
        from gpview_agent.__main__ import resolve_model_choice

        self.assertEqual(resolve_model_choice("1"), ("gpt", "gpt-6.2-sol"))
        self.assertEqual(resolve_model_choice("2"), ("gpt", "gpt-6.1-sol"))
        self.assertEqual(resolve_model_choice("4"), ("claude", "claude-sonnet-5-5"))
        self.assertEqual(resolve_model_choice("claude-opus-5-5"), ("claude", "claude-opus-5-5"))
        from gpview_agent.chat import normalize_api_key

        once = "sk-proj-example"
        self.assertEqual(normalize_api_key(once + once), once)
        self.assertEqual(normalize_api_key("Bearer " + once), once)
        from gpview_agent.chat import from_responses, responses_input

        system, items = responses_input(
            [
                {"role": "system", "content": "rules"},
                {"role": "user", "content": "square the cube"},
                {
                    "role": "assistant",
                    "response_output": [
                        {"type": "function_call", "call_id": "call-1", "name": "bash", "arguments": "{}"}
                    ],
                },
                {"role": "tool", "tool_call_id": "call-1", "content": "{\"ok\": true}"},
            ]
        )
        self.assertEqual(system, "rules")
        self.assertEqual(items[-1]["type"], "function_call_output")
        self.assertEqual(items[-1]["call_id"], "call-1")
        echoed = from_responses(
            {
                "output": [
                    {"type": "reasoning", "id": "rs_1"},
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": "Done."}],
                    },
                ]
            }
        )
        self.assertEqual(echoed["content"], "Done.")
        self.assertEqual(echoed["response_output"][0]["type"], "reasoning")

    def test_molecule_page_has_2d_and_3d(self):
        from gpview_agent.tools.molecule import view_molecule

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "water.xyz"
            path.write_text("3\nwater\nO 0 0 0\nH 0.96 0 0\nH -0.24 0.93 0\n")
            report = view_molecule({"path": str(path)})
            page = Path(report["output"]).read_text()
        self.assertEqual(report["views"], ["2d", "3d"])
        self.assertEqual(report["nbonds"], 2)
        self.assertIn(">2D<", page)
        self.assertIn(">3D<", page)
        self.assertIn(">Space<", page)
        self.assertIn("radialGradient", page)
        self.assertIn("#617388", page)
        self.assertIn("#e06633", page)
        self.assertIn(">Reset<", page)
        from gpview_agent.tools.molecule import COLORS, _symbol

        self.assertEqual(len(COLORS), 118)
        self.assertEqual(COLORS["Fe"], "#e06633")
        self.assertEqual(COLORS["Og"], "#ff6400")
        self.assertEqual(_symbol("FE"), "Fe")
        self.assertEqual(_symbol("26"), "Fe")
        from gpview_agent.tools.molecule import _bonds, load_atoms

        orders = [bond[2] for bond in _bonds(load_atoms(Path(__file__).resolve().parents[1] / "gpview_agent" / "examples" / "formaldehyde.xyz"))]
        self.assertEqual(orders.count(2), 1)

    def test_show_examples_returns_links(self):
        from gpview_agent.intent import choose_agent, classify_intent
        from gpview_agent.tools.molecule import stop_example_server

        from gpview_agent.router import route

        self.assertEqual(classify_intent("can you show some examples", []), "act")
        self.assertEqual(classify_intent("I want to view the molecule, can you give me an example", []), "act")
        self.assertEqual(classify_intent("I want to see 3d", []), "act")
        self.assertEqual(classify_intent("no, where is the link", []), "act")
        self.assertEqual(classify_intent("how to view a molecule", []), "answer")
        self.assertEqual(classify_intent("can you show me an example of gaussian opt input with dft?", []), "answer")
        self.assertNotEqual(route("can you show me an example of gaussian opt input with dft?", [])[1], "molecule-examples")
        self.assertEqual(route("I want to view the molecule, can you give me an example", [])[1], "molecule-examples")
        self.assertEqual(route("I want to see 3d", [])[1], "molecule-examples")
        self.assertEqual(route("where is the link", [])[1], "molecule-examples")
        self.assertEqual(choose_agent("can you show some examples", [], None), "structure")
        with tempfile.TemporaryDirectory() as tmp:
            try:
                report = run_request("can you show some examples", [], {"output": tmp})
                self.assertEqual(report["skill"], "molecule-examples")
                result = report["results"][0]["result"]
                self.assertTrue(result["link"].startswith("http://127.0.0.1:"))
                self.assertEqual(
                    [item["name"] for item in result["examples"]],
                    ["Water", "Ammonia", "Methane", "Formaldehyde", "Benzene"],
                )
                water = result["examples"][0]
                benzene = result["examples"][-1]
                self.assertEqual(water["nbonds"], 2)
                self.assertEqual(benzene["nbonds"], 12)
                index = _fetch(result["link"])
                page = _fetch(water["link"])
            finally:
                stop_example_server()
        self.assertIn("Water", index)
        self.assertIn('href="water.html"', index)
        self.assertIn(">2D<", page)
        self.assertIn(">3D<", page)

    def test_long_context_keeps_a_workspace_summary(self):
        from gpview_agent.chat import anthropic_messages
        from gpview_agent.context import compress, estimate_tokens
        from gpview_agent.workspace import prepare, reset

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            try:
                prepare(root)
                (root / "experiments" / "water_opt.gjf").write_text("#\n")
                (root / "logs" / "water.log").write_text("done\n")
                messages = [{"role": "system", "content": "You are GPView."}]
                messages.append({"role": "user", "content": "request 0 " + ("x" * 400000)})
                messages.append(
                    {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [{"id": "1", "function": {"name": "bash", "arguments": "{}"}}],
                    }
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": "1",
                        "name": "bash",
                        "content": '{"output": "experiments/water_opt.gjf", "natoms": 3}',
                    }
                )
                messages.append({"role": "assistant", "content": "wrote the input"})
                messages.append({"role": "user", "content": "latest question"})
                self.assertGreaterEqual(estimate_tokens(messages), 80_000)
                note = compress(messages)
                self.assertIn("100k", note)
                self.assertLess(estimate_tokens(messages), 100_000)
                self.assertEqual(messages[0]["content"], "You are GPView.")
                summary = next(message["content"] for message in messages if message.get("summary"))
                self.assertIn("water_opt.gjf", summary)
                self.assertIn("water.log", summary)
                self.assertIn("request 0", summary)
                self.assertEqual(messages[-1]["content"], "latest question")
                for index, message in enumerate(messages):
                    if message.get("role") == "tool":
                        self.assertIn("tool_calls", messages[index - 1])
                short = [{"role": "system", "content": "You are GPView."}, {"role": "user", "content": "hi"}]
                self.assertIsNone(compress(short))
                self.assertEqual(short[-1]["content"], "hi")
                system, _converted = anthropic_messages(messages)
                self.assertIn("You are GPView.", system)
                self.assertIn("water_opt.gjf", system)
            finally:
                reset()

    def test_bash_keeps_the_working_directory(self):
        from gpview_agent.tools.computer import bash
        from gpview_agent.workspace import prepare, reset

        with tempfile.TemporaryDirectory() as tmp:
            try:
                prepare(Path(tmp))
                first = bash({"command": "pwd"})
                self.assertEqual(first["code"], 0)
                self.assertIn(str(Path(tmp).resolve()), first["output"])
                moved = bash({"command": "mkdir -p nested && cd nested && pwd"})
                self.assertEqual(moved["code"], 0)
                self.assertTrue(moved["cwd"].endswith("nested"))
                stayed = bash({"command": "pwd"})
                self.assertEqual(stayed["cwd"], moved["cwd"])
            finally:
                reset()

    def test_workspace_keeps_files_local(self):
        import shlex
        import shutil

        from gpview_agent.registry import ToolError, registry
        from gpview_agent.tools.computer import bash
        from gpview_agent.workspace import prepare, reset, set_approver

        other = Path(tempfile.mkdtemp())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            try:
                prepare(root)
                made = bash({"command": "printf hi > experiments/note.txt"})
                self.assertEqual(made["code"], 0)
                self.assertEqual((root / "experiments" / "note.txt").read_text(), "hi")
                self.assertTrue((root / "logs").is_dir())
                with self.assertRaises(ToolError):
                    bash({"command": "touch ../outside.txt"})
                with self.assertRaises(ToolError):
                    bash({"command": "sudo ls"})
                denied = registry.call("bash", {"command": "printf x > /tmp/gpview-outside.txt"})
                self.assertFalse(denied["ok"])
                set_approver(lambda _reason: True)
                moved = bash({"command": f"cd {shlex.quote(str(other))} && pwd"})
                self.assertEqual(Path(moved["cwd"]), other.resolve())
                self.assertTrue((other / "logs").is_dir())
                self.assertTrue((other / "experiments").is_dir())
            finally:
                reset()
                shutil.rmtree(other, ignore_errors=True)

    def test_cube_slice_writes_an_svg(self):
        with tempfile.TemporaryDirectory() as tmp:
            cube = Path(tmp) / "orbital.cube"
            write_cube(cube, [-1.0, 2.0])
            report = run_request("slice this cube", [str(cube)], {})
            self.assertEqual(report["skill"], "cube-preview")
            svg = Path(report["results"][0]["result"]["output"])
            self.assertTrue(svg.is_file())
            self.assertIn("<svg", svg.read_text())
            surface = Path(tmp) / "orbital-surface.cube"
            write_cube(surface, [1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0], (2, 2, 2))
            shown = run_request("visualize this cube", [str(surface)], {})
            page = Path(shown["results"][0]["result"]["output"]).read_text()
            self.assertIn("surfaces", page)
            self.assertIn('id="level"', page)
            self.assertGreater(shown["results"][0]["result"]["triangles"], 0)

    def test_claude_tool_result_and_saved_key(self):
        import os
        from unittest.mock import patch

        from gpview_agent.chat import anthropic_messages, load_settings, save_key

        messages = [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "hi"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {"id": "1", "function": {"name": "bash", "arguments": "{\"command\": \"pwd\"}"}}
                ],
            },
            {"role": "tool", "tool_call_id": "1", "content": "{\"code\": 0}"},
        ]
        system, converted = anthropic_messages(messages)
        self.assertEqual(system, "sys")
        self.assertEqual(converted[-1]["content"][0]["type"], "tool_result")
        from gpview_agent.chat import from_anthropic

        thought = {"type": "thinking", "thinking": "", "signature": "sig"}
        echoed = from_anthropic(
            {"content": [thought, {"type": "tool_use", "id": "1", "name": "bash", "input": {"command": "pwd"}}]}
        )
        _, replayed = anthropic_messages([{"role": "user", "content": "hi"}, echoed])
        self.assertEqual(replayed[1]["content"][0], thought)
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config.json"
            env = {
                "GPVIEW_CONFIG": str(config),
                "GPVIEW_PROVIDER": "claude",
                "GPVIEW_MODEL": "",
                "GPVIEW_BASE_URL": "",
                "GPVIEW_API_KEY": "",
                "OPENAI_API_KEY": "",
                "ANTHROPIC_API_KEY": "",
            }
            with patch.dict(os.environ, env):
                save_key("claude", "sk-test")
                settings = load_settings()
            self.assertEqual(settings.provider, "claude")
            self.assertEqual(settings.model, "claude-sonnet-5-5")
            self.assertTrue(settings.ready)
            stored = config.read_text()
            self.assertIn("sk-test", stored)
            self.assertEqual(config.stat().st_mode & 0o777, 0o600)

    def test_gateway_accepts_slack_and_inbox(self):
        import json
        import threading
        import urllib.error
        import urllib.request

        from gpview_agent.gateway import encode_frame, parse_slack_socket, read_frame, serve_inbox

        encoded = encode_frame("create a log")

        def read(count: int, pending={"buf": encoded}) -> bytes:
            out = pending["buf"][:count]
            pending["buf"] = pending["buf"][count:]
            return out

        self.assertEqual(read_frame(read), (1, b"create a log"))
        direct = parse_slack_socket(
            {
                "envelope_id": "e1",
                "type": "events_api",
                "payload": {"event": {"type": "message", "channel_type": "im", "channel": "D1", "user": "U1", "text": "create h2o"}},
            }
        )
        self.assertEqual(direct["ack"]["envelope_id"], "e1")
        self.assertEqual(direct["turn"]["text"], "create h2o")
        self.assertEqual(direct["turn"]["chat"], "slack:D1")
        channel = parse_slack_socket(
            {
                "envelope_id": "e2",
                "type": "events_api",
                "payload": {"event": {"type": "message", "channel_type": "channel", "channel": "C1", "text": "noise"}},
            }
        )
        self.assertIsNone(channel["turn"])
        mention = parse_slack_socket(
            {
                "envelope_id": "e3",
                "type": "events_api",
                "payload": {"event": {"type": "app_mention", "channel": "C1", "user": "U1", "text": "<@UBOT> create a log", "ts": "1.2"}},
            }
        )
        self.assertEqual(mention["turn"]["text"], "create a log")
        self.assertEqual(mention["turn"]["thread"], "1.2")
        import os
        from unittest.mock import patch

        from gpview_agent.gateway import save_slack, slack_allowed, status_text

        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config.json"
            env = {
                "GPVIEW_CONFIG": str(config),
                "GPVIEW_SLACK_BOT_TOKEN": "",
                "GPVIEW_SLACK_APP_TOKEN": "",
                "GPVIEW_SLACK_ALLOWED_USERS": "",
                "GPVIEW_GATEWAY_TOKEN": "",
            }
            with patch.dict(os.environ, env):
                save_slack("xoxb-secret-token", "xapp-secret-token", ["U01ABC"])
                text = status_text()
            self.assertNotIn("xoxb-secret-token", text)
            self.assertNotIn("xapp-secret-token", text)
            self.assertIn("1 member allowed", text)
            stored = config.read_text()
            self.assertIn("xoxb-secret-token", stored)
            self.assertEqual(config.stat().st_mode & 0o777, 0o600)
        self.assertFalse(slack_allowed("U01ABC", []))
        self.assertTrue(slack_allowed("U01ABC", ["U01ABC"]))
        self.assertFalse(slack_allowed("U99", ["U01ABC"]))
        server = serve_inbox(lambda chat, text: f"{chat}:{text}", "secret", "127.0.0.1", 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_address[1]
        url = f"http://127.0.0.1:{port}/v1/message"
        body = b'{"text": "hello", "chat": "telegram"}'
        try:
            denied = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(denied, timeout=2)
            self.assertEqual(caught.exception.code, 401)
            caught.exception.close()
            allowed = urllib.request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json", "Authorization": "Bearer secret"},
            )
            with urllib.request.urlopen(allowed, timeout=2) as response:
                loaded = json.loads(response.read().decode())
            self.assertEqual(loaded["reply"], "inbox:telegram:hello")
        finally:
            server.shutdown()
            server.server_close()

    def test_gaussian_job_writes_the_input_and_a_log(self):
        import shutil

        from gpview_agent.intent import classify_intent
        from gpview_agent.loop import plan
        from gpview_agent.registry import registry
        from gpview_agent.tools.gaussian import job_arguments, wants_gaussian_job
        from gpview_agent.workspace import prepare, reset

        from gpview_agent.router import route
        from gpview_agent.__main__ import _agent_brief

        phrase = "can you create a h2o opt gausian"
        self.assertEqual(classify_intent(phrase, []), "act")
        self.assertEqual(classify_intent("how do I create a gaussian input", []), "answer")
        self.assertEqual(route(phrase, []), ("structure", "gaussian-job"))
        self.assertEqual(route("show me an example of gaussian opt input", []), ("structure", "display-structure"))
        brief = _agent_brief("structure", "gaussian-job")
        self.assertIn("gaussian_job", brief)
        self.assertNotIn("classify_file", brief)
        self.assertTrue(wants_gaussian_job(phrase))
        self.assertFalse(wants_gaussian_job("how does a gaussian optimization work"))
        self.assertIsNone(job_arguments("create a waterfall gaussian"))
        spec = job_arguments(phrase)
        self.assertEqual(spec["name"], "h2o_opt")
        self.assertEqual(spec["route"], "#p B3LYP/6-31G(d) Opt FormCheck")
        hf = job_arguments("create a hf sto-3g water")
        self.assertEqual(hf["route"], "#p HF/STO-3G Opt FormCheck")
        self.assertEqual(plan(phrase, [], {}), [("gaussian_job", spec)])
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            try:
                prepare(folder)
                result = registry.call("gaussian_job", spec)
            finally:
                reset()
            self.assertTrue(result["ok"])
            gjf = folder / "experiments" / "h2o_opt.gjf"
            log = folder / "logs" / "h2o_opt.log"
            written = gjf.read_text()
            self.assertIn("#p B3LYP/6-31G(d) Opt FormCheck", written)
            self.assertIn("%chk=experiments/h2o_opt.chk", written)
            self.assertIn("O ", written)
            self.assertGreater(log.stat().st_size, 0)
            self.assertEqual(result["chk"], str(folder / "experiments" / "h2o_opt.chk"))
            self.assertEqual(result["fchk"], str(folder / "experiments" / "h2o_opt.fchk"))
            self.assertEqual(result["formchk"], "formchk experiments/h2o_opt.chk experiments/h2o_opt.fchk")
            self.assertEqual(result["rwfdump"], "rwfdump experiments/h2o_opt.chk logs/h2o_opt_633.txt 633R")
            self.assertIn(result["rwfdump"], log.read_text())
            if not (shutil.which("g16") or shutil.which("g09")):
                self.assertIn("g16: command not found\n", log.read_text())
            self.assertEqual(result["input"], str(gjf))
            self.assertEqual(result["log"], str(log))
            self.assertNotIn("error", result)
            existing = folder / "experiments" / "kept.gjf"
            existing.write_text("#p HF/STO-3G SP\n\nkept\n\n0 1\nH 0.0 0.0 0.0\n\n")
            original = existing.read_text()
            try:
                prepare(folder)
                kept = registry.call("gaussian_job", {"name": "kept", "path": str(existing)})
            finally:
                reset()
            self.assertEqual(existing.read_text(), original)
            self.assertTrue(kept["ok"])
            self.assertTrue((folder / "logs" / "kept.log").is_file())

    def test_gateway_service_restarts_and_the_readme_is_current(self):
        from gpview_agent.gateway import launchd_plist, systemd_unit

        unit = systemd_unit(["/usr/bin/gpview", "gateway", "run"], "/home/tshi/gpview")
        self.assertIn("Restart=on-failure", unit)
        self.assertIn("RestartPreventExitStatus=2", unit)
        self.assertIn("StartLimitBurst=5", unit)
        self.assertIn("ExecStart=/usr/bin/gpview gateway run", unit)
        self.assertIn("WorkingDirectory=/home/tshi/gpview", unit)
        spaced = systemd_unit(["/usr/bin/gpview", "gateway", "run"], "/home/tshi/my jobs")
        self.assertIn('WorkingDirectory="/home/tshi/my jobs"', spaced)
        self.assertNotIn("xoxb-", unit)
        plist = launchd_plist(["/usr/bin/gpview", "gateway", "run"], "/home/tshi/gpview")
        self.assertIn("<key>KeepAlive</key>", plist)
        self.assertIn("<string>gateway</string>", plist)
        self.assertIn("<string>run</string>", plist)
        readme = (Path(__file__).resolve().parent.parent / "README.md").read_text()
        self.assertNotIn("are not converted", readme)
        self.assertIn("unrestricted", readme)
        self.assertIn("NAMD and NA-ESMD are not part of GPView", readme)
        from gpview_agent.commands import command_reply
        from gpview_agent.gateway import _pong, read_frame
        from gpview_agent.screen import ENTER_SCREEN

        self.assertIsNone(command_reply("create a water gaussian opt"))
        self.assertIsNone(command_reply("/home/tshi/water.fchk"))
        gateway_reply = command_reply("/gateway")
        self.assertIn("GPView gateway", gateway_reply)
        self.assertNotIn("xoxb-", gateway_reply)
        self.assertIn("Unknown command", command_reply("/notacommand"))
        self.assertIn("\033[?1007h", ENTER_SCREEN)
        self.assertNotIn("\033[?1000h", ENTER_SCREEN)

        payload = b"p" * 200
        encoded = _pong(payload)

        def read(count: int, pending={"buf": encoded}) -> bytes:
            out = pending["buf"][:count]
            pending["buf"] = pending["buf"][count:]
            return out

        self.assertEqual(read_frame(read), (0xA, payload))


def _write_fchk(path: Path, nbasis: int, contraction: float = 1.0, ci=(1.0,), scf=(0.0,)) -> None:
    coordinates = "0.0 0.0 0.0"
    shells = " ".join(["0"] * nbasis)
    ones = " ".join(["1"] * nbasis)
    exponents = " ".join(["1.0"] * nbasis)
    contractions = " ".join([str(contraction)] * nbasis)
    identity = []
    for row in range(nbasis):
        identity.extend("1.0" if row == col else "0.0" for col in range(nbasis))
    lines = [
        "job",
        f"Number of atoms I {1}",
        f"Charge I {0}",
        f"Multiplicity I {1}",
        f"Number of electrons I {2}",
        f"Number of alpha electrons I {1}",
        f"Number of beta electrons I {1}",
        f"Number of basis functions I {nbasis}",
        "Atomic numbers I N= 1",
        "1",
        "Nuclear charges R N= 1",
        "1.0",
        "Current cartesian coordinates R N= 3",
        coordinates,
        f"Shell types I N= {nbasis}",
        shells,
        f"Number of primitives per shell I N= {nbasis}",
        ones,
        f"Shell to atom map I N= {nbasis}",
        ones,
        f"Primitive exponents R N= {nbasis}",
        exponents,
        f"Contraction coefficients R N= {nbasis}",
        contractions,
        f"Alpha Orbital Energies R N= {nbasis}",
        " ".join(["-0.5"] * nbasis),
        f"Alpha MO coefficients R N= {nbasis * nbasis}",
        " ".join(identity),
        f"Total CI Density R N= {len(ci)}",
        " ".join(str(value) for value in ci),
        f"Total SCF Density R N= {len(scf)}",
        " ".join(str(value) for value in scf),
    ]
    path.write_text("\n".join(lines) + "\n")


def _wfx_occupations(path: Path) -> list[float]:
    import re

    match = re.search(
        r"<Molecular Orbital Occupation Numbers>\s*(.*?)\s*</Molecular Orbital Occupation Numbers>",
        path.read_text(),
        re.S,
    )
    return [float(token) for token in match.group(1).split()]

