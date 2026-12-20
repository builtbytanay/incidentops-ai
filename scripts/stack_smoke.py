"""Full-stack smoke with a real worker kill and PostgreSQL checkpoint recovery."""
import json
import os
import subprocess
import time
import urllib.request

API = 'http://127.0.0.1:8000'
KEY = os.getenv('APP_API_KEY', 'local-development-token-change-me')


def request(path, data=None, base=API):
    headers = {'X-API-Key': KEY, 'Content-Type': 'application/json'}
    raw = None if data is None else json.dumps(data).encode()
    with urllib.request.urlopen(urllib.request.Request(base + path, data=raw, headers=headers), timeout=10) as response:
        return json.load(response)


def until(fn, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            result = fn()
            if result:
                return result
        except (OSError, ValueError):
            pass
        time.sleep(1)
    raise AssertionError('Timed out waiting for the expected stack state')


def main():
    until(lambda: request('/health/ready'))
    until(lambda: request('/openapi.json', base='http://127.0.0.1:8001'))
    request('/deploy/v2', {}, base='http://127.0.0.1:8001')
    try:
        request('/checkout', {}, base='http://127.0.0.1:8001')
    except urllib.error.HTTPError as error:
        assert error.code == 500
    payload = request('/incident', base='http://127.0.0.1:8001')
    created = request('/api/incidents', payload)
    job = created['id']
    assert created['created']
    assert not request('/api/incidents', payload)['created']

    def get_job():
        return request('/api/incidents/' + job)
    until(lambda: 'triage' in get_job()['checkpoints'])
    # CI enables a demo-only pause after the saved triage checkpoint and a five-second lease.
    subprocess.run(['docker', 'compose', 'kill', '-s', 'SIGKILL', 'worker'], check=True)
    subprocess.run(['docker', 'compose', 'up', '-d', '--no-deps', 'worker'], check=True)
    until(lambda: get_job()['status'] == 'awaiting_review')
    detail = get_job()
    assert detail['claims'] >= 2
    assert len([attempt for attempt in detail['attempts'] if attempt['stage'] == 'triage']) == 1
    assert detail['checkpoints']['report']['probable_cause']['statement'] == 'deployment config timeout regression'
    request(f'/api/incidents/{job}/reviews', {'decision': 'revise', 'comment': 'Check alternate causes', 'expected_revision': 1})
    until(lambda: get_job()['status'] == 'awaiting_review')
    request(f'/api/incidents/{job}/reviews', {'decision': 'approve', 'comment': 'Proposal reviewed', 'expected_revision': 2})
    assert get_job()['status'] == 'approved'
    # Human approval records a decision; the sample remains broken until explicitly restored here.
    request('/deploy/v1', {}, base='http://127.0.0.1:8001')
    assert request('/checkout', {}, base='http://127.0.0.1:8001')['status'] == 'ok'
    print(json.dumps({'status': 'passed', 'incident_id': job, 'worker_kill_recovered': True,
                      'triage_reexecuted': False, 'human_revision_and_approval': True}))


if __name__ == '__main__':
    main()
