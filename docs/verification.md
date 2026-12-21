# Verification record

Source: [CI run 50688451787](https://github.com/builtbytanay/incidentops-ai/actions/runs/50688451787), commit `dcfc87380ffe7bead5edda3cfb2e85492e2e788d`.

| Check | Observed result |
| --- | --- |
| Ruff | Passed |
| Python tests | 18 passed; upstream deprecation warnings remain visible |
| Three-case scripted benchmark | Passed; fixture label matches 3/3, invalid-reference stages 0/12 |
| React production build | Passed |
| Browser end-to-end | 1 test passed in 12.3 seconds |
| Browser coverage | Replay, evidence inspection, revision, approval, audit, no uncaught browser errors, mobile overflow check |
| Docker build | Passed |
| Full stack | PostgreSQL, Redis, Celery worker/beat, API, and synthetic checkout started |
| Worker-kill recovery | Passed; killed worker after persisted triage; replacement resumed without a second triage attempt |
| Human review | Revision and approval passed against PostgreSQL-backed API |
| Explicit sample restoration | Synthetic v1 restored by the test; approval did not execute a change |

The full-stack test emitted:

```json
{
  "status": "passed",
  "worker_kill_recovered": true,
  "triage_reexecuted": false,
  "human_revision_and_approval": true
}
```

`dashboard.png` and `demo.mp4` were generated from the successful browser run. The MP4 is a transcoded copy of the Playwright recording. The recorded run used a disposable SQLite database and the polling worker; full-stack PostgreSQL/Celery recovery was verified in a separate step of the same CI job.

No live LLM call, semantic quality evaluation, load test, public deployment, or real production incident was performed. See the evaluation and operations documents for these boundaries.
