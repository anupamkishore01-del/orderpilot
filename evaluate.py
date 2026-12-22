"""Run the agent on messages first, then open the answer key to score its output."""

import json
from pathlib import Path

from orderpilot import ask, build_agent
from storage import ROOT


def load(name):
    return [
        json.loads(row)
        for row in (ROOT / name).read_text(encoding="utf-8-sig").splitlines()
        if row.strip()
    ]


def evaluate():
    agent = build_agent()
    results = {t["id"]: ask(agent, t["message"]) for t in load("tickets.jsonl")}
    truth = load("expected.jsonl")
    assert len(results) == len(truth) == len({r["id"] for r in truth}) == 30
    fields = ["decision", "policy", "tools"]
    score = {k: 0 for k in [*fields, "all", "citation"]}
    misses = []
    for target in truth:
        key = target["id"]
        actual = results[key]
        checks = {k: target[k] == actual[k] for k in fields}
        policy = target["policy"]
        checks["citation"] = (
            actual["answer"].endswith("[" + policy + "]")
            if policy
            else "[" not in actual["answer"]
        )
        checks["all"] = all(checks.values())
        for field, passed in checks.items():
            score[field] += int(passed)
        if target["decision"] == "escalate" and actual["decision"] != "escalate":
            misses.append(key)
    return results, score, misses


if __name__ == "__main__":
    results, score, misses = evaluate()
    Path(".local").mkdir(exist_ok=True)
    with Path(".local/predictions.jsonl").open("w", encoding="utf-8") as out:
        for key, value in results.items():
            print(json.dumps({"id": key, **value}), file=out)
    print(
        json.dumps(
            {"tickets": len(results), "matches": score, "missed_handoffs": misses},
            indent=2,
        )
    )
    raise SystemExit(int(score["all"] != len(results)))
