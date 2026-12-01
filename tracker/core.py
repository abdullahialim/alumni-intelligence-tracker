"""Match roster profiles, retain decisions, and assemble a source-linked digest."""
from datetime import date
from hashlib import sha256
from html import escape
import re
from urllib.parse import urlsplit

from tracker.model import tokens


def contains(haystack, phrase):
    needle = " ".join(tokens(phrase))
    return bool(needle) and f" {needle} " in haystack


_SPONSOR_BEFORE = re.compile(
    r"(?:\b(?:sponsored|supported|funded|presented) by|\bin partnership with|"
    r"\bwith (?:support|sponsorship) from|\bsponsors? include) $"
)
_SPONSOR_AFTER = re.compile(
    r"^ (?:sponsored|sponsors|co sponsored|is (?:a|the) sponsor|"
    r"was (?:a|the) sponsor|for (?:venue )?sponsorship)\b"
)


def name_forms(person):
    names = [person["name"], *person["aliases"]]
    variants = set()
    for name in names:
        words = tokens(name)
        if len(words) >= 2 and re.fullmatch(r"[a-z]+", words[0]):
            variants.add(" ".join([words[0][0], *words[1:]]))
    return names, sorted(variants)


def employment_mentions(title, body, organization):
    """Allow a separate affiliation mention even if the organization also sponsors the event."""
    phrase = " ".join(tokens(organization))
    if not phrase:
        return False
    occurrence = re.compile(r"(?<!\S)" + re.escape(phrase) + r"(?!\S)")
    for text in (title, body):
        for clause in re.split(r"[.!?;\n؟؛]", text):
            words = " " + " ".join(tokens(clause)) + " "
            for match in occurrence.finditer(words):
                if (not _SPONSOR_BEFORE.search(words[:match.start()])
                        and not _SPONSOR_AFTER.search(words[match.end():])):
                    return True
    return False


def pair_id(person_id, article_id):
    return f"{person_id}:{article_id}"


def article_id(url):
    return sha256(url.encode()).hexdigest()[:24]


def checked_url(url):
    if any(c.isspace() or ord(c) < 32 for c in url):
        raise ValueError(f"Invalid URL: {url!r}")
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username:
        raise ValueError(f"Expected an HTTP(S) URL: {url!r}")
    return url


def unique_index(rows, key):
    index = {}
    for row in rows:
        value = row[key]
        if not isinstance(value, str) or not value.strip() or ":" in value and key == "id":
            raise ValueError(f"Invalid {key}: {value!r}")
        if value in index:
            raise ValueError(f"Duplicate {key}: {value}")
        index[value] = row
    return index


def candidates(roster, articles, model, settings, method):
    rows = []
    first_day = date.fromisoformat(settings["start"])
    last_day = date.fromisoformat(settings["end"])
    if first_day > last_day:
        raise ValueError("Start date must be on or before end date")
    if method not in {"context", "name-only"}:
        raise ValueError(f"Unknown matching method: {method}")
    cutoff = settings["event_threshold"]
    if not 0 <= cutoff <= 1 or settings["dedup_days"] < 0:
        raise ValueError("Invalid event threshold or deduplication window")
    unique_index(roster, "id")
    unique_index(articles, "id")
    name_variants = [(person, *name_forms(person)) for person in roster]
    for article in articles:
        checked_url(article["url"])
        if not first_day <= date.fromisoformat(article["date"]) <= last_day:
            continue
        title = article["title"]
        body = article["excerpt"]
        headline = " " + " ".join(tokens(title)) + " "
        content = headline + " ".join(tokens(body)) + " "
        category, strength = model.predict(f"{title} {body}")
        for person, names, initials in name_variants:
            exact_name = any(contains(content, name) for name in names)
            initial_match = not exact_name and any(contains(content, name) for name in initials)
            if not exact_name and not initial_match:
                continue
            name_in_title = any(contains(headline, name) for name in names + initials)
            mentions = [term for term in person["organizations"] if contains(content, term)]
            organizations = [term for term in mentions if employment_mentions(title, body, term)]
            roles = [term for term in person["roles"] if contains(content, term)]
            # Generated initials have a higher ambiguity burden than explicit roster names.
            verified = bool(organizations and (roles or (exact_name and name_in_title)))
            if method == "name-only":
                identity = "accepted"
            elif verified:
                identity = "accepted"
            else:
                identity = "review"
            event_confirmed = category != "other" and strength >= cutoff
            if identity == "review":
                status = "review"
                reason = "Insufficient identity evidence"
            elif event_confirmed:
                status = "accepted"
                reason = "Identity and event gates passed"
            elif category == "other" and strength >= cutoff:
                status = "rejected"
                reason = "Classifier indicates no tracked milestone"
            else:
                status = "review"
                reason = "Event classifier score below threshold"
            rows.append({
                "pair_id": pair_id(person["id"], article["id"]),
                "person_id": person["id"], "person": person["name"], **article,
                "identity": identity, "identity_evidence": {"name_in_title": name_in_title,
                                                            "initial_variant": initial_match,
                                                            "organizations": organizations,
                                                            "sponsor_only_mentions": [term for term in mentions if term not in organizations],
                                                            "roles": roles},
                "category": category, "model_score": round(strength, 6),
                "automatic_status": status, "status": status, "reason": reason,
            })
    return rows


def apply_reviews(rows, reviews):
    by_pair = {row["pair_id"]: row for row in rows}
    for key, review in unique_index(reviews, "pair_id").items():
        row = by_pair.get(key)
        if not row or row["status"] != "review":
            raise ValueError(f"Review must target a queued match: {key}")
        status = review["status"]
        if status not in {"accepted", "rejected"} or not review["note"].strip():
            raise ValueError(f"Review requires accepted/rejected and a note: {key}")
        if status == "accepted":
            category = review["category"]
            if category not in {"appointment", "award", "speaking", "ai_adoption"}:
                raise ValueError(f"Accepted review requires a tracked category: {key}")
            row["category"] = category
        row["status"] = status
        row["review_note"] = review["note"]


def digest(rows, days):
    kept = []
    for row in sorted(rows, key=lambda item: (item["date"], item["pair_id"])):
        if row["status"] != "accepted":
            continue
        row["duplicate_of"] = None
        for original in kept:
            if (row["person_id"], row["category"]) != (original["person_id"], original["category"]):
                continue
            if (date.fromisoformat(row["date"]) - date.fromisoformat(original["date"])).days > days:
                continue
            same_title = tokens(row["title"]) == tokens(original["title"])
            if row["url"] == original["url"] or same_title:
                row["duplicate_of"] = original["pair_id"]
                break
        if row["duplicate_of"] is None:
            kept.append(row)
    return list(reversed(kept))


FOLLOW_UP = {
    "appointment": "Consider an alumni recognition note.",
    "award": "Consider recognition or a newsletter mention.",
    "speaking": "Consider inviting the alumnus to a related Academy event.",
    "ai_adoption": "Consider following up for an Academy peer-learning case.",
}


def render_digest(rows, settings, source_errors):
    items = []
    for row in rows:
        e = escape
        follow_up = FOLLOW_UP.get(row["category"], "")
        items.append(
            f'<article><h2><a href="{e(row["url"])}">{e(row["title"])}</a></h2>'
            f'<p>{e(row["person"])} · {e(row["category"].replace("_", " "))} · '
            f'{e(row["date"])} · {e(row["source"])}</p>'
            f'<p dir="auto">{e(row["excerpt"])}</p><p>{e(follow_up)}</p></article>'
        )
    events = "\n".join(items) or "<p>No approved events in this date window.</p>"
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><title>Alumni intelligence digest</title>
<style>
body {{ max-width: 48rem; padding: 2rem 1rem; margin: auto; font: 1rem/1.55 system-ui; color: #142b35 }}
article {{ border-top: 1px solid #becdd3; padding-bottom: .5rem }}
h2 {{ font-size: 1.15rem }} a {{ color: #12566b }}
</style>
<h1>Alumni intelligence digest</h1>
<p>{escape(settings["start"])} to {escape(settings["end"])} · {len(rows)} events · {len(source_errors)} source errors</p>
<p>{escape(settings.get("dataset_notice", ""))}</p>
{events}
</html>
"""
