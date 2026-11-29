"""Exercise an installed agent in a real POSIX pseudo-terminal, without an API key."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import pty
import select
import signal
import struct
import termios
import tempfile
import time


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--python', type=Path, required=True)
    cli.add_argument('--output', type=Path, required=True)
    args = cli.parse_args()
    interpreter = str(args.python.absolute())
    captured = bytearray()
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        (folder/'water.xyz').write_text('2\nwater\nH 0 0 0\nH 0 0 1\n')
        pid, master = pty.fork()
        if pid == 0:
            os.chdir(folder)
            environment = os.environ.copy()
            for name in list(environment):
                if name.startswith(('GPVIEW_', 'OPENAI_', 'ANTHROPIC_')) or name in ('PYTHONPATH', 'PYTHONHOME'):
                    environment.pop(name)
            environment.update(TERM='xterm-256color', GPVIEW_CONFIG=str(folder/'missing-config.json'))
            os.execve(interpreter, [interpreter, '-I', '-m', 'gpview_agent'], environment)
        fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack('HHHH', 24, 80, 0, 0))

        def wait_for(predicate):
            deadline = time.monotonic()+20
            while time.monotonic() < deadline:
                if select.select([master], [], [], .1)[0]:
                    try:
                        data = os.read(master, 65536)
                    except OSError:
                        data = b''
                    if not data:
                        raise RuntimeError('agent closed unexpectedly: '+captured.decode(errors='replace')[-2000:])
                    captured.extend(data)
                if predicate():
                    return
            raise TimeoutError(captured.decode(errors='replace')[-3000:])

        exited = False
        try:
            wait_for(lambda: b'offline' in captured)
            os.write(master, b'/act measure water.xyz --atoms 1,2\r')
            wait_for(lambda: b'measure_structure: ok' in captured or b'measure_structure: ok' in captured.replace(b'\r\n', b''))
            wait_for(lambda: (folder/'logs/agent-jobs.json').exists())
            os.write(master, b'--sigma broken\r')
            wait_for(lambda: b'could not convert' in captured)
            os.write(master, b'/plan visualize water.xyz --output planned.html\r')
            wait_for(lambda: b'No tools ran.' in captured)
            assert not (folder/'planned.html').exists()
            os.write(master, b'/act visualize water.xyz --output view.html\r')
            wait_for(lambda: (folder/'view.html').is_file())
            wait_for(lambda: len(json.loads((folder/'logs/agent-jobs.json').read_text())) == 3)
            # Move left, delete and insert to correct /quix to /quit.
            os.write(master, b'/quix\x1b[D\x1b[3~t\r')
            deadline = time.monotonic()+10
            while time.monotonic() < deadline:
                child, status = os.waitpid(pid, os.WNOHANG)
                if child:
                    exited = True
                    assert os.waitstatus_to_exitcode(status) == 0
                    break
                time.sleep(.05)
            assert exited, 'edited quit command did not close the session'
            jobs = json.loads((folder/'logs/agent-jobs.json').read_text())
            assert all(job['status'] == 'completed' for job in jobs)
            report = {'status': 'passed', 'terminal': 'Linux POSIX PTY, 80x24',
                      'checks': ['offline measurement', 'invalid option recovery', 'plan without output',
                                 'browser HTML output', 'persistent job index', 'cursor editing and clean exit'],
                      'jobs': len(jobs)}
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, indent=2)+'\n')
            print(json.dumps(report, indent=2))
        finally:
            if not exited:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
            os.close(master)


if __name__ == '__main__':
    main()
