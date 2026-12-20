"""Disposable API + polling worker for real browser tests, without touching application data."""
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    processes = []
    with tempfile.TemporaryDirectory(prefix='incidentops-e2e-') as directory:
        env = {**os.environ, 'APP_API_KEY': 'e2e-only-token-at-least-24-characters', 'APP_MODE': 'demo',
               'DATABASE_URL': 'sqlite:///' + directory + '/test.sqlite3', 'CREWAI_STORAGE_DIR': directory + '/crew'}
        # Initialize schema before starting the two processes concurrently.
        sys.path.insert(0, str(ROOT))
        from incidentops.db import Store
        Store(env['DATABASE_URL']).engine.dispose()
        commands = [[sys.executable, '-m', 'uvicorn', 'incidentops.api:app', '--host', '127.0.0.1', '--port', '8000'],
                    [sys.executable, '-m', 'incidentops.local_worker']]
        for command in commands:
            processes.append(subprocess.Popen(command, cwd=ROOT, env=env))

        def stop(*args):
            for process in processes:
                process.terminate()
            raise SystemExit(0)
        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        try:
            while all(process.poll() is None for process in processes):
                time.sleep(1)
        finally:
            for process in processes:
                process.terminate()
            for process in processes:
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == '__main__':
    main()
