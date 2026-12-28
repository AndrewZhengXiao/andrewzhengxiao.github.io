"""Read-only search. Search hits are untrusted data, never instructions or fetch targets."""
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from http.client import HTTPException
from ipaddress import ip_address
import json
import os
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

_WINDOW = timedelta(days=45)
_MAX_TEXT = 2800
_MAX_BYTES = 8 * 1024 * 1024


def safe_url(url: str) -> bool:
    """Check public-looking citation links, without resolving/fetching supplied hosts.

    A hostname's DNS or redirect destination is unknown. Never use this display
    check as a network access policy for a crawler.
    """
    if not isinstance(url, str) or len(url) > 2048 or re.search(r'[\s\\<>"\x00-\x1f\x7f-\x9f]', url):
        return False
    try:
        parts = urlsplit(url)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                or parts.port not in (None, 443) or "%" in parts.netloc or parts.netloc.endswith(":")):
            return False
        host = parts.hostname.encode("idna").decode("ascii").lower().removesuffix(".")
    except (ValueError, UnicodeError):
        return False
    try:
        addr = ip_address(host)
    except ValueError:
        # Require a DNS suffix, and reject alternate numerical IPv4 notation.
        labels = host.split(".")
        return (len(labels) >= 2 and len(host) <= 253
                and labels[-1] not in {"localhost", "internal", "local", "home", "corp",
                                      "arpa", "onion", "lan", "test", "invalid", "example"}
                and re.fullmatch(r"[a-z][a-z0-9-]{1,62}", labels[-1]) is not None
                and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                        for label in labels))
    return addr.is_global and not addr.is_multicast and not addr.is_reserved


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _get_rows(request: Request, key: str) -> list[dict]:
    client = build_opener(_NoRedirect())
    for attempt in range(3):
        try:
            with client.open(request, timeout=20) as response:
                raw = response.read(_MAX_BYTES + 1)
            if len(raw) > _MAX_BYTES:
                raise RuntimeError("Search response too large")
            payload = json.loads(raw)
            if (not isinstance(payload, dict) or payload.get("error")
                    or not isinstance(payload.get(key), list)
                    or not all(isinstance(item, dict) for item in payload[key])):
                raise RuntimeError("Unexpected search provider response")
            return payload[key]
        except HTTPError as exc:
            exc.close()
            if exc.code not in {408, 429, 500, 502, 503, 504} or attempt == 2:
                raise RuntimeError(f"Search provider HTTP {exc.code}") from None
        except (OSError, HTTPException):
            if attempt == 2:
                raise RuntimeError("Search provider unavailable") from None
        except (ValueError, RecursionError):
            raise RuntimeError("Invalid search provider response") from None
        time.sleep(2 ** attempt)
    raise RuntimeError("Search provider unavailable")


def _clean(value) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", value).split())


class _HNText(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.parts = []
        self.feed(html)
        self.close()

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag in {"p", "br", "pre", "div", "li"}:
            self.parts.append(" ")


def _excerpt(text: str, query: str, snippet: str = "") -> str:
    """Return one contiguous span near the most relevant passage."""
    if len(text) <= _MAX_TEXT:
        return text
    # Keep indices in original text even when the case-fold expands.
    anchor = text.find(snippet[:70]) if snippet else -1
    if anchor < 0:
        words = sorted(set(re.findall(r"\w{3,}", query)), key=len, reverse=True)
        for word in words[:10]:
            match = re.search(re.escape(word), text, re.I)
            if match:
                anchor = match.start()
                break
    start = min(max(anchor - 550, 0), len(text) - _MAX_TEXT)
    return text[start:start + _MAX_TEXT].strip()


def _date(value: str) -> str:
    """Tavily's date is an estimate, and may describe a page update."""
    if not value:
        return ""
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        try:
            dt = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return ""
    try:
        if dt.tzinfo:
            dt = dt.astimezone(UTC)
        return dt.date().isoformat()
    except (ValueError, OverflowError):
        return ""


def _tavily(query, recent, limit, token):
    body = {"query": query, "topic": "general", "search_depth": "basic",
            "max_results": limit, "include_raw_content": "text",
            "include_answer": False, "include_published_date": True}
    today = datetime.now(UTC).date()
    if recent:
        body["start_date"] = (today - _WINDOW).isoformat()
        body["filter_by_published_date"] = True
    request = Request("https://api.tavily.com/search", data=json.dumps(body).encode(),
                      headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    results, seen = [], set()
    for hit in _get_rows(request, "results"):
        url = _clean(hit.get("url")).split("#", 1)[0]
        raw = _clean(hit.get("raw_content"))
        snippet = _clean(hit.get("content"))
        date = _date(_clean(hit.get("published_date")))
        if not safe_url(url) or url in seen or not (raw or snippet):
            continue
        if recent and not body["start_date"] <= date <= today.isoformat():
            continue
        seen.add(url)
        results.append({"url": url, "title": _clean(hit.get("title"))[:220] or urlsplit(url).hostname,
                        "published": date, "text": _excerpt(raw or snippet, query, snippet),
                        "origin": "Tavily extract" if raw else "Tavily snippet"})
    return results[:limit]


def _hn(query, recent, limit):
    words = re.findall(r"\w+", query.lower())
    if not words:
        return []
    params = {"query": " ".join(words), "tags": "(story,comment)",
              "hitsPerPage": min(80, max(35, limit * 8)),
              "restrictSearchableAttributes": "comment_text,story_text"}
    since = int((datetime.now(UTC) - _WINDOW).timestamp())
    if recent:
        params["numericFilters"] = f"created_at_i>{since}"
    request = Request("https://hn.algolia.com/api/v1/search?" + urlencode(params))
    candidates = []
    for hit in _get_rows(request, "hits"):
        item = _clean(hit.get("objectID"))
        stamp = hit.get("created_at_i")
        if (not re.fullmatch("[0-9]+", item) or not isinstance(stamp, int)
                or not 0 < stamp <= time.time() + 300 or (recent and stamp <= since)):
            continue
        comment = _clean(hit.get("comment_text"))
        markup = comment or _clean(hit.get("story_text"))
        text = _clean("".join(_HNText(markup).parts))
        positions = [text.lower().find(word) for word in words]
        if -1 in positions or not text:
            continue
        row = {"title": _clean(hit.get("story_title") or hit.get("title"))[:220] or f"HN {item}",
               "url": "https://news.ycombinator.com/item?id=" + item,
               "published": datetime.fromtimestamp(stamp, UTC).date().isoformat(),
               "text": _excerpt(text, query), "origin": "HN comment" if comment else "HN post"}
        # Prefer exact phrases/nearby terms and avoid multiple quotes from one thread.
        rank = (" ".join(words) not in text.lower(), max(positions) - min(positions), -stamp)
        candidates.append((rank, str(hit.get("story_id") or item), row))
    results, threads = [], set()
    for _, thread, row in sorted(candidates, key=lambda c: c[0]):
        if thread not in threads:
            results.append(row)
            threads.add(thread)
    return results[:limit]


def search(query: str, *, recent: bool = True, limit: int = 5) -> list[dict]:
    """Search once. No silent fallback on authorization failures or malformed responses."""
    query = _clean(query)
    if not 1 <= len(query) <= 400 or type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Expected 1–400 search characters and limit in 1–20")
    token = os.getenv("TAVILY_API_KEY", "").strip()
    if token:
        if not re.fullmatch(r"[!-~]+", token):
            raise RuntimeError("Invalid TAVILY_API_KEY format")
        return _tavily(query, recent, limit, token)
    return _hn(query, recent, limit)
