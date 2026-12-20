# Evaluation protocol

## Current measured evidence

`docs/evaluation.json` is a local run of three synthetic cases through all four real CrewAI task stages with a scripted LLM provider. It measures fixture label consistency, reference validation, and elapsed time. The observed label-match rate is 3/3 and invalid-reference-stage rate is 0/12. Timing depends on hardware and startup state.

The scripted provider contains case-selection rules, so a perfect fixture score is expected and says nothing about live reasoning quality. No provider requests were made, so provider cost is zero. Semantic unsupported-claim rate is deliberately `null`, not inferred from valid IDs.

## Live-model evaluation design

1. Add independent incidents covering deployments, pool exhaustion, dependency outages, misleading correlated events, contradictory evidence, and insufficient evidence. Keep tuning and held-out cases separate.
2. Run each case in live mode with a fixed model identifier, configuration, source snapshot, and revision. Record report, attempted stages, timings, usage, and any missing usage.
3. Have a reviewer label root-cause correctness and unsupported factual claims using the supplied evidence. If possible, use two reviewers and resolve disagreements. Keep reviewers blind to model variants.
4. Compute root-cause accuracy as correctly labeled cases / labeled cases. Report abstention behavior separately for insufficient-evidence cases.
5. Compute semantic unsupported-claim rate as unsupported factual claims / all reviewed factual claims. Do not equate it with citation-ID validity.
6. Report median/p95 end-to-end latency, failed-stage rate, saved token-price estimates, unknown usage, and provider billing separately. Repeat cases to observe variance.

Suggested annotation columns: `case_id, model, expected_cause, root_cause_correct, should_abstain, did_abstain, factual_claims, unsupported_claims, elapsed_ms, known_cost_usd, unknown_usage, reviewer`.

After independent review, run `python scripts/score_annotations.py --input your-annotations.csv`. The scorer requires `root_cause_correct` (`0` or `1`), `factual_claims`, `unsupported_claims`, and a nonempty `reviewer`. It weights the unsupported-claim rate by reviewed claim counts rather than averaging per-case percentages. There are no fabricated human annotations in the repository.

## Recovery and API evidence

Unit/integration tests cover idempotent alert creation, conflicting payloads, scope bounds, redaction examples, stale-worker fencing, checkpoint skip on restart, retry budgets, prior-report retention, stale review rejection, authentication, and body limits.

CI adds real PostgreSQL/Redis/Celery process-level recovery and a browser review workflow. These establish behavior under the tested failure path; they are not a load test or a proof of all distributed-system failure modes.
