"""Evaluate article-level acceptance and role alerts on the frozen challenge cases."""
from tracker.__main__ import load
from tracker.core import candidates
from tracker.role_watch import role_flags


def challenge_results(roster, model, settings):
    fixture = load("evaluation/challenge.json")
    articles = [case["article"] for case in fixture]
    roster = [{**person, "role_watch_domains": ["press.bluedune.example"]}
              if person["id"] == "p2" else person for person in roster]
    decisions = {(row["id"], row["person_id"]): row["status"]
                 for row in candidates(roster, articles, model, settings, "context")}
    flags = {(row["article_id"], row["person_id"]) for row in role_flags(roster, articles, settings)}
    before = {row["id"]: row for row in load("evaluation/challenge_before.json")["cases"]}

    def meets_expectation(expected, decision, flagged):
        return {
            "accept": decision == "accepted",
            "not_accept": decision != "accepted",
            "role_flag": flagged,
            "no_role_flag": not flagged,
        }[expected]

    results = []
    for case in fixture:
        ident = case["article"]["id"]
        key = (ident, case["person_id"])
        decision = decisions.get(key, "no_match")
        flagged = key in flags
        expected = case["expected"]
        prior = before[ident]
        results.append({"id": ident, "expected": expected, "before": prior["decision"],
                        "after": decision, "role_flag": flagged,
                        "before_pass": meets_expectation(expected, prior["decision"], prior["role_flag"]),
                        "after_pass": meets_expectation(expected, decision, flagged)})
    return {"cases": results, "before_correct": sum(row["before_pass"] for row in results),
            "after_correct": sum(row["after_pass"] for row in results), "total": len(results)}
