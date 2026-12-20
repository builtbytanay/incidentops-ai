import argparse
import json
import statistics
import time
from pathlib import Path

from .agents import run_stage
from .schemas import STAGES, IncidentInput, validate_references


def benchmark():
    """Scripted-fixture regression benchmark, not a live-model quality measurement."""
    rows = []
    for case in json.loads(Path('fixtures/golden.json').read_text()):
        incident = IncidentInput.model_validate_json((Path('fixtures') / case['fixture']).read_text())
        prior, duration, invalid = {}, 0, 0
        for stage, schema in STAGES.items():
            before = time.perf_counter()
            output, _ = run_stage(stage, incident, prior)
            duration += time.perf_counter() - before
            try:
                validate_references(schema.model_validate(output), incident)
            except ValueError:
                invalid += 1
            prior[stage] = output
        predicted = prior['report']['probable_cause']['statement']
        rows.append({'fixture': case['fixture'], 'expected': case['expected_cause'], 'predicted': predicted,
                     'matches_expected': predicted == case['expected_cause'],
                     'invalid_reference_stages': invalid, 'elapsed_ms': round(duration * 1000)})
    return {'mode': 'scripted-demo-regression', 'live_model_evaluated': False,
            'warning': 'Outputs are fixture-driven; matching labels does not measure generative reasoning quality.',
            'cases': rows, 'fixture_label_match_rate': statistics.mean(row['matches_expected'] for row in rows),
            'invalid_reference_stage_rate': sum(row['invalid_reference_stages'] for row in rows) / (4 * len(rows)),
            'median_incident_ms': statistics.median(row['elapsed_ms'] for row in rows), 'provider_cost_usd': 0,
            'semantic_unsupported_claim_rate': None,
            'semantic_evaluation_note': 'Requires independent human annotation; valid IDs do not prove claims.'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', default='data/evaluation.json')
    args = parser.parse_args()
    result = benchmark()
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
