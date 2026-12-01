"""Review-only alerts for a named employer announcing a replacement in a tracked role."""
from datetime import date
import re
from urllib.parse import urlsplit

from tracker.core import checked_url, contains, name_forms
from tracker.model import tokens


def role_flags(roster, articles, settings):
    start = date.fromisoformat(settings["start"])
    end = date.fromisoformat(settings["end"])
    watchers = []
    for person in roster:
        domains = person.get("role_watch_domains", [])
        if not isinstance(domains, list) or any(
            not isinstance(domain, str) or not re.fullmatch(r"[a-zA-Z0-9.-]+", domain)
            for domain in domains
        ):
            raise ValueError("role_watch_domains must be a list of exact hostnames")
        if domains:
            watchers.append((person, {domain.lower() for domain in domains}))
    flags = []
    for article in articles:
        if not start <= date.fromisoformat(article["date"]) <= end:
            continue
        host = urlsplit(checked_url(article["url"])).hostname
        title = " ".join(tokens(article["title"]))
        content = " " + title + " " + " ".join(tokens(article["excerpt"])) + " "
        for person, domains in watchers:
            if host not in domains:
                continue
            names, initials = name_forms(person)
            if any(contains(content, name) for name in names + initials):
                continue
            for role in person["roles"]:
                phrase = " ".join(tokens(role))
                if phrase and re.search(
                    r"\b(?:appoints|appointed|names|named) .+? as "
                    r"(?:(?:new|interim|acting) )?" + re.escape(phrase) + r"$", title
                ):
                    flags.append({
                        "person_id": person["id"], "person": person["name"], "article_id": article["id"],
                        "url": article["url"], "title": article["title"], "date": article["date"],
                        "role_on_file": role, "status": "review",
                        "reason": "An approved employer source named someone in a role on file. Verify the incumbent's status.",
                    })
                    break
    return flags
