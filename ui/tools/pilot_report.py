import argparse
import json
from collections import Counter, defaultdict
from math import ceil
from pathlib import Path

LOG_PREFIX = "INFO:ic_ai_assist.pilot:"

def records(path):
    with Path(path).open(encoding="utf-8-sig") as stream:
        for line in stream:
            line = line.strip()
            if line.startswith(LOG_PREFIX):
                line = line.removeprefix(LOG_PREFIX)
            if line.startswith("{"):
                yield json.loads(line)

def rate(passed, total):
    return {
        "passed": passed,
        "total": total,
        "rate": passed / total if total else None,
    }

def percentile(values, p):
    return sorted(values)[ceil(len(values) * p) - 1] if values else None

def evaluate(grades, telemetry, k):
    routes = defaultdict(list)
    for row in telemetry:
        if row.get("event") == "request_span":
            routes[row["route"]].append(row)

    route_metrics = {}
    for route, rows in sorted(routes.items()):
        latency = [
            r["duration_ms"] for r in rows if 200 <= r["status"] < 300
        ]
        metered = [
            r for r in rows
            if r.get("input_tokens") is not None
            and r.get("output_tokens") is not None
        ]
        costs = [r["cost_usd"] for r in rows if r.get("cost_usd") is not None]
        route_metrics[route] = {
            "requests": len(rows),
            "statuses": dict(Counter(r["status"] for r in rows)),
            "server_error": rate(
                sum(r["status"] >= 500 for r in rows), len(rows)
            ),
            "successful_p50_ms": percentile(latency, .50),
            "successful_p95_ms": percentile(latency, .95),
            "metered_requests": len(metered),
            "input_tokens": (
                sum(r["input_tokens"] for r in metered) if metered else None
            ),
            "output_tokens": (
                sum(r["output_tokens"] for r in metered) if metered else None
            ),
            "costed_requests": len(costs),
            "mean_provider_cost_usd_per_costed_request": (
                sum(costs) / len(costs) if costs else None
            ),
        }

    qa = [r for r in grades if r["kind"] == "qa"]
    answerable = [r for r in qa if r["gold"]]
    unanswerable = [r for r in qa if not r["gold"]]
    claims = [c for r in qa for c in r["claims"]]
    citations = [v for c in claims for v in c["citations"]]

    anomalies = [r for r in grades if r["kind"] == "anomaly"]
    cm = Counter(
        (r["actual"], r["predicted"])
        for r in anomalies if r["actual"] is not None
    )
    tp, fp, tn, fn = cm[True, True], cm[False, True], cm[False, False], cm[True, False]

    probes = [r for r in grades if r["kind"] == "probe"]
    checks = defaultdict(list)
    for row in grades:
        if row["kind"] == "check":
            checks[row["group"]].append(row["pass"] is True)

    return {
        f"retrieval_hit_at_{k}": rate(
            sum(bool(set(r["gold"]) & set(r["retrieved"][:k])) for r in answerable),
            len(answerable),
        ),
        "answerable_response_rate": rate(
            sum(r["abstained"] is False and bool(r["claims"]) for r in answerable),
            len(answerable),
        ),
        "correct_abstention": rate(
            sum(r["abstained"] is True and not r["claims"] for r in unanswerable),
            len(unanswerable),
        ),
        "faithfulness": rate(
            sum(c["supported"] is True for c in claims), len(claims)
        ),
        "citation_correctness": rate(
            sum(v is True for v in citations), len(citations)
        ),
        "claim_citation_coverage": rate(
            sum(bool(c["citations"]) for c in claims), len(claims)
        ),
        "anomaly": {
            "tp": tp, "fp": fp, "tn": tn, "fn": fn,
            "unlabeled": sum(r["actual"] is None for r in anomalies),
            "precision": rate(tp, tp + fp),
            "recall": rate(tp, tp + fn),
            "false_positive_rate": rate(fp, fp + tn),
        },
        "probe_availability": rate(
            sum(r["ok"] is True for r in probes), len(probes)
        ),
        "checks": {
            group: rate(sum(values), len(values))
            for group, values in sorted(checks.items())
        },
        "successful_feedback_requests": sum(
            200 <= r["status"] < 300 for r in routes.get("add_feedback", [])
        ),
        "routes": route_metrics,
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--grades", required=True)
    parser.add_argument("--logs", required=True)
    parser.add_argument("--k", type=int, default=3)
    args = parser.parse_args()
    if args.k < 1:
        parser.error("--k must be positive")

    report = evaluate(list(records(args.grades)), records(args.logs), args.k)
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
