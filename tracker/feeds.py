"""Optional adapter for operator-configured RSS and Atom feeds."""
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.request import urlopen
import xml.etree.ElementTree as ET

from tracker.core import article_id, checked_url

MAX_FEED_BYTES = 2_000_000


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def plain_text(value):
    parser = PlainText()
    parser.feed(value or "")
    parser.close()
    return " ".join(" ".join(parser.parts).split())


def publication_day(value):
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        pass
    try:
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        instant = parsedate_to_datetime(value)
    if instant is None or instant.tzinfo is None:
        raise ValueError("Timestamp needs a timezone")
    return instant.astimezone(timezone.utc).date().isoformat()


def feed_articles(payload, source):
    root = ET.fromstring(payload)
    kind = root.tag.rsplit("}", 1)[-1]
    if kind == "rss":
        entries = root.findall("./channel/item")
    elif kind == "feed":
        entries = root.findall("./{*}entry")
    else:
        raise ValueError(f"Unsupported feed format: {kind}")
    rows, errors = [], []
    for number, item in enumerate(entries, 1):
        def field(*keys):
            for key in keys:
                element = item.find(f"./{{*}}{key}")
                if element is not None:
                    return "".join(element.itertext()).strip()
            return ""

        try:
            if kind == "feed":
                link = next((node.get("href", "") for node in item.findall("./{*}link")
                             if node.get("rel", "alternate") == "alternate"), "")
            else:
                link = field("link")
            url = checked_url(link)
            title = plain_text(field("title"))
            if not title:
                raise ValueError("Missing title")
            rows.append({
                "id": article_id(url), "source": source, "url": url, "title": title,
                "date": publication_day(field("pubDate", "published", "updated", "date")),
                "excerpt": plain_text(field("description", "summary", "content"))[:2500],
            })
        except (ValueError, OverflowError) as exc:
            errors.append({"source": source, "entry": number, "error": str(exc)})
    return rows, errors


def fetch_feeds(sources, opener=urlopen):
    rows, errors = {}, []
    for source in sources:
        name = source["name"]
        try:
            url = checked_url(source["url"])
            with opener(url, timeout=10) as response:
                payload = response.read(MAX_FEED_BYTES + 1)
            if len(payload) > MAX_FEED_BYTES:
                raise ValueError("Feed exceeds size limit")
            if b"\x00" in payload:
                raise ValueError("Only UTF-8-compatible feed encodings are supported")
            if b"<!DOCTYPE" in payload.upper():
                raise ValueError("Feed contains a document type declaration")
            feed_rows, feed_errors = feed_articles(payload, name)
            errors.extend(feed_errors)
            for row in feed_rows:
                rows.setdefault(row["id"], row)
        except (OSError, ValueError, ET.ParseError) as exc:
            errors.append({"source": name, "error": str(exc)})
    return list(rows.values()), errors
