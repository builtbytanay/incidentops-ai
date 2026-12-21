"""Score reviewer annotations; does not infer factual correctness from citation validity."""
import argparse
import csv
import json
from pathlib import Path


def score(rows):
    if not rows:
        raise ValueError('At least one independently reviewed case is required')
    correct, claims, unsupported = 0, 0, 0
    for row in rows:
        label = int(row['root_cause_correct'])
        total, invalid = int(row['factual_claims']), int(row['unsupported_claims'])
        if label not in (0, 1) or total < 0 or not 0 <= invalid <= total or not row['reviewer'].strip():
            raise ValueError('Invalid annotation counts or missing reviewer')
        correct += label
        claims += total
        unsupported += invalid
    return {'reviewed_cases': len(rows), 'root_cause_accuracy': correct / len(rows),
            'reviewed_factual_claims': claims,
            'semantic_unsupported_claim_rate': unsupported / claims if claims else None}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', required=True)
    parser.add_argument('--output', default='data/annotation-scores.json')
    args = parser.parse_args()
    with open(args.input, newline='') as stream:
        result = score(list(csv.DictReader(stream)))
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
