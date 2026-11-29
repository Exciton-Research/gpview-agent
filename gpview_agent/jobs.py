"""Bounded local job index: status, tool names and output paths, never API credentials or transcripts."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
import uuid


class JobHistory:
    def __init__(self, folder: Path):
        self.path = folder/'logs'/'agent-jobs.json'

    def records(self):
        try:
            records = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return []
        return [r for r in records if isinstance(r, dict) and 'id' in r][-100:] if isinstance(records, list) else []

    def begin(self, mode):
        return Job(self, mode)

    def save(self, record):
        records = self.records()
        records.append(record)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(f'.agent-jobs-{uuid.uuid4().hex}.tmp')
        try:
            with temporary.open('x', encoding='utf-8') as stream:
                if os.name == 'posix':
                    os.fchmod(stream.fileno(), 0o600)
                json.dump(records[-100:], stream, indent=2, ensure_ascii=False)
                stream.write('\n')
            temporary.replace(self.path)
        finally:
            temporary.unlink(missing_ok=True)

    def describe(self, identifier=None):
        records = self.records()
        if not records:
            return 'No completed jobs in this folder yet.'
        if identifier is None:
            return '\n'.join(f"{r['id']}  {r.get('started', '')}  {r.get('status', '?')}  "
                             f"{r.get('seconds', 0):.1f}s  {', '.join(r.get('tools', [])) or r.get('mode', '')}"
                             for r in records[-20:])
        matches = records[-1:] if identifier == 'latest' else [r for r in records if r['id'] == identifier]
        if not matches:
            return f'No job with id {identifier}. Use /history to list jobs.'
        record = matches[-1]
        lines = [f"{record['id']} · {record.get('status', '?')}"]
        for filename in record.get('files', []):
            lines.append(f"{'exists' if Path(filename).exists() else 'missing'}  {filename}")
        return '\n'.join(lines if len(lines)>1 else lines+['No output files were recorded.'])


class Job:
    def __init__(self, history, mode):
        self.history, self.started = history, time.monotonic()
        self.record = {'id': uuid.uuid4().hex[:10], 'mode': mode,
                       'started': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                       'tools': [], 'files': []}

    def tool(self, name, result):
        self.record['tools'].append(name)
        candidates = list(result.get('files', [])) if isinstance(result.get('files'), list) else []
        for key in ('output', 'log', 'gjf', 'xyz', 'html'):
            if isinstance(result.get(key), str):
                candidates.append(result[key])
        # A shell's output is console text, not an output filename.
        if name == 'bash':
            return
        for value in candidates[:100]:
            if isinstance(value, str) and len(value) < 4096 and '\n' not in value:
                path = Path(value).expanduser()
                if path.is_file():
                    filename = str(path.resolve())
                    if filename not in self.record['files']:
                        self.record['files'].append(filename)
        self.record['files'] = self.record['files'][:100]

    def finish(self, status):
        self.record.update(status=status, seconds=round(time.monotonic()-self.started, 3))
        self.history.save(self.record)
