"""Run the evidence-guard ablation on fixed, answer-independent cases."""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.evidence_guard import MODES, validate_grounding


def evaluate(cases, mode):
    rows = []
    durations = []
    for case in cases:
        started = time.perf_counter_ns()
        errors = validate_grounding(
            mode, case['claims'], case['reply'], case['payloads'])
        durations.append((time.perf_counter_ns() - started) / 1_000_000)
        accepted = not errors
        rows.append({
            'id': case['id'],
            'expected_accept': case['expected_accept'],
            'accepted': accepted,
            'errors': errors,
        })

    true_accept = sum(row['expected_accept'] and row['accepted'] for row in rows)
    false_reject = sum(row['expected_accept'] and not row['accepted'] for row in rows)
    false_accept = sum(not row['expected_accept'] and row['accepted'] for row in rows)
    true_reject = sum(not row['expected_accept'] and not row['accepted'] for row in rows)
    positives = true_accept + false_reject
    negatives = false_accept + true_reject
    return {
        'mode': mode,
        'cases': len(rows),
        'true_accept': true_accept,
        'false_reject': false_reject,
        'false_accept': false_accept,
        'true_reject': true_reject,
        'accuracy': round((true_accept + true_reject) / len(rows), 3),
        'false_accept_rate': round(false_accept / negatives, 3) if negatives else 0,
        'false_reject_rate': round(false_reject / positives, 3) if positives else 0,
        'mean_latency_ms': round(statistics.mean(durations), 4),
        'estimated_model_cost': 0,
        'results': rows,
    }


def main():
    parser = argparse.ArgumentParser(description='Compare evidence-grounding modes')
    parser.add_argument(
        '--cases', type=Path, default=Path('evaluation/grounding_cases.json'))
    parser.add_argument(
        '--output', type=Path, default=Path('output/evaluation/grounding-ablation.json'))
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text(encoding='utf-8-sig'))
    report = {'cases_file': str(args.cases), 'modes': [
        evaluate(cases, mode) for mode in sorted(MODES)
    ]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for result in report['modes']:
        print(
            f"{result['mode']:12} accuracy={result['accuracy']:.3f} "
            f"false_accept={result['false_accept_rate']:.3f} "
            f"false_reject={result['false_reject_rate']:.3f} "
            f"latency={result['mean_latency_ms']:.4f}ms"
        )
    print(f'report={args.output}')


if __name__ == '__main__':
    main()
