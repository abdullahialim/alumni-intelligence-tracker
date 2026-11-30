# Evaluation protocol and interpretation

## Frozen benchmark v1

Eight fictional profiles, 32 fictional articles, 31 in the November date window, 27 detected name candidates and 16 unique target events. The original proposal contemplated a 30–50-person pilot from a 350-plus community. The committed benchmark is smaller and exercises controlled failure cases. The 60 training passages contain no evaluation article or roster ID. They share milestone vocabulary with the separate scenario articles. The labels describe facts of authored scenarios and are unavailable at inference. They are neither external reporting nor independently obtained judgments.

The labels use `pair_id` (person ID and article ID), `correct_identity`, expected `category`, and an `event_id` when a relevant event exists. Articles without any relevant roster story can have no label. The duplicate coverage in a01 and a02 shares event e01. Fixture input dates, thresholds and the source sample version are tracked in Git.

| Metric | Numerator | Denominator | Proposal target |
| --- | --- | --- | --- |
| Match precision | Correct identity pairs automatically accepted for a digest candidate | All automatically accepted pairs before deduplication | 95% |
| Fixture event recall | Unique labeled relevant events represented by a correct identity in the digest | All 16 labeled unique events within the fixture window | 80% |
| Digest relevance proxy | Digest items for a correct identity and relevant event with the expected event category | All output digest items | 80% |

Recall treats a real event with an incorrect category as discovered. Relevance requires the correct category and is a stricter protocol signal than detection. It does not reproduce the proposal's human editorial rating. If a denominator is zero, the result is undefined. The recall denominator tracks candidate-corpus coverage, not public-news recall.

## Comparison and failure analysis

Run `python -m evaluation.run` from the repository root. Both methods see the same 32 articles and use the same name aliases, model, date window, deduplication and event-score threshold. The comparison isolates the gate that requires organization evidence plus headline-name or role evidence. There are no reviewer overrides in either row.

| Method | Match precision | Fixture recall | Relevance proxy |
| --- | ---: | ---: | ---: |
| Name-only | 16/22 (72.7%) | 15/16 (93.8%) | 15/21 (71.4%) |
| Context | 15/16 (93.8%) | 14/16 (87.5%) | 14/15 (93.3%) |

The context gate removes five automatically accepted namesakes and admits one in a22, where the employer sponsors the event but the named speaker is a different person. It sends the real employer change a09 to review, while both methods miss a25 because the unseen initialed name never becomes a candidate. With a review decision the example recovers a09. This demonstration is excluded from the headline results. An identical headline repeated on a second source is suppressed while the underlying pair remains in the audit.

Thresholds 0.40, 0.55 and 0.75 produce the same three headline ratios. At 0.90, contextual recall falls to 13/16 and precision is 14/15 because the stronger classification filter does not address the identity error. Model scores are uncalibrated. These checks use the same small fixture and are descriptive. The design cannot infer relationships from word proximity, rule out every namesake, or estimate the coverage of approved live sources.

## Independent follow-up procedure

1. Fix the roster, approved source list, event definitions and dates before collecting the evaluation sample. Use consented or publicly documented professional identifiers.
2. Have a reviewer who did not develop the tracker manually search those sources and label distinct in-scope events without seeing tracker output. Keep the evidence URL for every reference event and record ambiguity.
3. Have a second reviewer label an overlapping sample independently, including accepted, queued and unmatched cases. Record coverage and disagreements, then resolve them with evidence before scoring.
4. Compare source discovery against the benchmark. For digest relevance, have reviewers score against a short editorial rubric: specific Academy use, named alumnus, identifiable update and supporting source. Report reviewer coverage, disagreements, and raw fractions.
