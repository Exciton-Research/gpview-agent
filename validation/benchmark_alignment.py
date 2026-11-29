"""Measure warm agent overhead against the desktop's headless analysis pipeline.

Run with installed gpview-agent and gpview wheels. No API, Qt, or VTK is used.
"""
import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
import statistics
import tempfile
import time

import gpview
import gpview_agent
import numpy
import scipy
from gpview.analysis import parser, run
from gpview.workbench import analysis_plan
from gpview_agent.loop import run_request


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--output', type=Path, required=True)
    cli.add_argument('--iterations', type=int, default=5)
    args = cli.parse_args()
    if args.iterations < 1:
        cli.error('iterations must be positive')
    report = {'python': platform.python_version(), 'platform': platform.platform(),
              'gpview': version('gpview'), 'agent': gpview_agent.__version__,
              'numpy': numpy.__version__, 'scipy': scipy.__version__,
              'iterations': args.iterations, 'quality': 0, 'engine': 'numpy',
              'scope': 'Warm FCHK-to-density cube, including conversion and disk writes; no API, GUI or C++ timing.',
              'cases': []}
    data = Path(gpview.__file__).with_name('reference_data')
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        for name, job in [('h2', 'density'), ('water', 'density'), ('oh', 'density-total')]:
            source = data/name/'wavefunction.fchk'
            actual, expected = folder/name/'agent/density.cub', folder/name/'desktop/density.cub'
            expected.parent.mkdir(parents=True)

            def agent():
                result = run_request('build a density cube', [str(source)], {'quality': 0, 'output': str(actual)})
                if not result['results'][0]['result'].get('ok'):
                    raise RuntimeError(result)

            def desktop():
                for stage in analysis_plan('grid', source, expected, {'quality': 0, 'job': job}):
                    run(parser().parse_args(stage))

            agent()
            desktop()
            timings = {'agent': [], 'desktop': []}
            for iteration in range(args.iterations):
                order = [('agent', agent), ('desktop', desktop)]
                for label, operation in order if iteration % 2 else reversed(order):
                    started = time.perf_counter()
                    operation()
                    timings[label].append(time.perf_counter()-started)
                if actual.read_bytes() != expected.read_bytes():
                    raise AssertionError(f'{name}: agent and desktop cubes differ')
            medians = {label: statistics.median(values) for label, values in timings.items()}
            report['cases'].append({'molecule': name, 'job': job, 'byte_identical': True,
                                    'sha256': hashlib.sha256(actual.read_bytes()).hexdigest(),
                                    'median_seconds': medians, 'samples_seconds': timings,
                                    'agent_over_desktop': medians['agent']/medians['desktop']})
    report['status'] = 'passed'
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
