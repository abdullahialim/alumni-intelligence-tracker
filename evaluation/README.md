# Evaluation protocol and interpretation

## Controlled benchmark

The original 32 fictional articles contain 31 in-window records and 16 distinct in-window target events. The 60 training passages contain no evaluation article or roster ID. The scenario labels are authored and are unavailable at inference. A separate article-category file covers all 32 headlines and excerpts, including namesakes, articles without roster matches, and the out-of-window article.

| Metric | Numerator | Denominator |
| --- | --- | --- |
| Match precision | Automatically accepted pairs with a correct identity | All automatically accepted pairs before deduplication |
| Fixture event recall | Distinct reference events with a correct identity in the digest | All 16 distinct in-window reference events |
| Digest relevance proxy | Digest items with a correct identity, relevant event, and correct category | All digest items |
| Article classifier accuracy | Correct predicted article categories | All supplied records, before date and identity filtering |
| Per-category accuracy | Correct predictions for a reference category | All records with that reference category |

Run `python -m tracker` first to create the run directory, then run `python -m evaluation.run --output run/reproduced-results.json`. Both matching methods share inputs, classifier, decision threshold, and deduplication. The current name-only baseline sees the expanded aliases and bypasses the context gate. The revision recovers the initialed event a25 and queues the sponsor-only attribution in a22. The remaining context miss, a09, is queued because the new employer differs from the roster. The prior behavior is reproducible at commit `172eaad55de7db8f0c78beb43d357d0fc8885430`.

The Wilson intervals are descriptive binomial intervals. Articles can repeat people or events. The intervals express small denominators without establishing population uncertainty for these convenience samples.

## Targeted challenge

Ten synthetic challenge cases targeting known failure modes were committed before the revised code ([fixture commit `4391614`](https://github.com/abdullahialim/alumni-intelligence-tracker/commit/4391614b5f2576ee32e8bc4652a3428a0fa98ce3)). The commit order documents the sequence in the repository. `challenge_before.json` records outputs from the prior context implementation. The ten cases cover generated initials, sponsorship wording, reliable affiliation evidence alongside sponsorship, and trusted-source role succession. The role-alert cases check approved publisher, incumbent name and role. They are synthetic, targeted cases. Success does not establish accuracy in a new population or for unrelated wording.

## Public-record audit

`pilot/evidence.json` contains the 16 public URLs and headlines, pseudonymous person IDs, reference labels, classification predictions, recorded linking decisions and review flags. It omits the roster, private aliases and original excerpts. The classifier uses vocabulary counts. `python -m evaluation.audit_pilot --check` reconstructs its prediction on each record from those counts and recomputes the audit totals. The underlying identity decisions were replayed with private inputs and can be checked against the labeled public evidence. They cannot be regenerated from the exported token counts.

The pilot category labels are relative to alumni milestones. An unrelated speaker or a successor who is not an alumnus can correctly generate an editorial lead without constituting a standard alumni event. The colleague independently surfaced six source records, and the Academy lead reported comparing event types for all 16. The two are different review tasks. Row-level independent event labels were not retained in this public export. The pilot is retrospective. News coverage, editing time, and scheduled operation remain unmeasured.
