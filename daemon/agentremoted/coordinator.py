"""Machine-wide, durable dispatch to existing sessions across harnesses.

One worker serializes dispatched turns, including across batches. Closing a
client does not stop work. Restarted daemons monitor an adopted job but never
replay a turn whose launch outcome is unknown (device installs aren't idempotent).
"""
import copy
import json
import logging
import threading
import time
import uuid
from pathlib import Path
from .config import CONFIG_DIR

log = logging.getLogger(__name__)
TERMINAL = {'done', 'error', 'stopped', 'interrupted'}


class Coordinator:
    def __init__(self, resolve, path=None, interval=1, autostart=True):
        self.resolve = resolve
        self.path = Path(path or CONFIG_DIR / 'coordinator.json')
        self.interval = interval
        self.lock = threading.RLock()
        self.wake = threading.Event()
        self.closed = threading.Event()
        try:
            self.runs = json.loads(self.path.read_text())
            if not isinstance(self.runs, list):
                self.runs = []
        except (OSError, ValueError):
            self.runs = []
        for run in self.runs:
            for task in run['tasks']:
                if task['status'] == 'launching':
                    task.update(status='interrupted', error='Daemon restarted during launch; inspect the session before retrying.')
        self.thread = threading.Thread(target=self._loop, daemon=True, name='session-coordinator')
        if autostart:
            self.start()

    def start(self):
        if self.thread.ident is None:
            self.thread.start()

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.runs), encoding='utf-8')
        tmp.replace(self.path)

    def list(self):
        with self.lock:
            return copy.deepcopy(list(reversed(self.runs)))

    def create(self, prompt, targets, request_id, coordinator_key=""):
        with self.lock:
            for run in self.runs:
                if run['request_id'] == request_id:
                    return copy.deepcopy(run)
            if sum(any(t['status'] not in TERMINAL for t in r['tasks']) for r in self.runs) >= 20:
                raise ValueError('Too many pending coordinator requests')
            run = dict(id=uuid.uuid4().hex[:16], request_id=request_id,
                       prompt=prompt, coordinator_key=coordinator_key, created_at=time.time(), tasks=[])
            for target in targets:
                run['tasks'].append(dict(target, status='queued', job_id='', result='', error='', phase=''))
            self.runs.append(run)
            # Bound history without dropping pending work.
            completed = [r for r in self.runs if all(t['status'] in TERMINAL for t in r['tasks'])]
            for old in completed[:-100]:
                self.runs.remove(old)
            self._save()
            self.wake.set()
            return copy.deepcopy(run)

    def cancel(self, run_id):
        """Cancel undispatched work; already running turns keep their Stop UI."""
        with self.lock:
            run = next((r for r in self.runs if r['id'] == run_id), None)
            if not run:
                return False
            for task in run['tasks']:
                if task['status'] in ('queued', 'waiting'):
                    task.update(status='stopped', error='Cancelled before dispatch')
            self._save()
            return True

    def tick(self):
        with self.lock:
            active = False
            changed = False
            # Recover / watch every in-flight job before allowing another
            # dispatch. A blocked permission also holds the device queue.
            for run in self.runs:
                for task in run['tasks']:
                    if task['status'] != 'running':
                        continue
                    try:
                        context = self.resolve(task)
                        job = context['jobs'].get(task['job_id'])
                        if not job:
                            task.update(status='interrupted', error='Job no longer available; inspect the session before retrying.')
                        else:
                            snap = job.snapshot(len(job.events))
                            task['phase'] = ('Needs permission' if snap.get('pending_permission') else
                                             'Needs answer' if snap.get('pending_question') else job.phase or '')
                            task['result'] = (snap.get('result_text') or '')[-12000:]
                            task['error'] = snap.get('error') or ''
                            task['status'] = snap['status'] if snap['status'] in TERMINAL else 'running'
                            if task['status'] == 'done' and not task['result'] and context.get('result'):
                                task['result'] = context['result']()[-12000:]
                            task['session_id'] = snap.get('new_session_id') or task['session_id']
                            active |= task['status'] == 'running'
                        changed = True
                    except Exception as e:
                        task.update(status='interrupted', error=str(e)[:500])
                        changed = True
            if not active:
                for run in self.runs:
                    for task in run['tasks']:
                        if task['status'] not in ('queued', 'waiting'):
                            continue
                        try:
                            context = self.resolve(task)
                            if (context.get('busy', lambda: False)()
                                    or context['jobs'].running_for_session(task['session_id'])):
                                task['status'] = 'waiting'
                                changed = True
                                continue
                            task['status'] = 'launching'
                            self._save()  # crash barrier: never blindly replay
                            instruction = ('[Machine coordinator ' + run['id'] + ']\n'
                                           'The user selected this session for the following shared task. '
                                           'Carry it out for THIS project using its existing instructions. '
                                           'Report the actual outcome and any blocker. Do not claim success '
                                           'without verification. For device installs, verify the connected '
                                           'device; if more than one device is available, ask which to use. '
                                           'Do not rebuild unless the instruction asks for it.\n\n' + run['prompt'])
                            job = context['start'](instruction)
                            task.update(status='running', job_id=job.id)
                        except Exception as e:
                            log.exception('coordinator dispatch failed')
                            task.update(status='error', error=str(e)[:500])
                        self._save()
                        return
            if changed:
                self._save()

    def _loop(self):
        while not self.closed.is_set():
            try:
                self.tick()
            except Exception:
                log.exception('coordinator tick failed')
            self.wake.wait(self.interval)
            self.wake.clear()

    def close(self):
        self.closed.set()
        self.wake.set()
        if self.thread.ident is not None:
            self.thread.join(timeout=3)
