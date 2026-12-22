"""Offline A103 checks. Inputs come from a point-in-time public evidence review."""
from datetime import datetime


def instant(value):
    if not isinstance(value, str):
        return None
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return None
    return result if result.utcoffset() is not None else None


def documented(item):
    sources = item.get("sources")
    return (isinstance(sources, list) and bool(sources)
            and all(isinstance(s, str) and s.strip() for s in sources)
            and isinstance(item.get("reason"), str) and bool(item["reason"].strip()))


def event_level(event, cutoff, policy):
    if not isinstance(event, dict) or not documented(event):
        return "pending"
    public = instant(event.get("published_at"))
    if not public or public > cutoff or event.get("verified") is not True:
        return "pending"
    stage, impact = event.get("stage"), event.get("impact")
    if stage not in policy["stages"] or impact not in policy["impacts"]:
        return "pending"
    if event.get("conflict") is not False or impact == "unresolved":
        return "pending"
    if stage in ("announced", "effective", "relief", "proposal"):
        if event.get("official") is not True:
            return "pending"
    if stage == "relief":
        # A partial waiver cannot close the remaining exposure.
        if event.get("fully_resolved") is not True or impact != "none":
            return "pending"
        return "clear"
    if impact == "material":
        # Concrete damage during a proposal needs a separate disruption record.
        return "exclude" if stage in ("announced", "effective", "disruption") else "pending"
    if impact == "none":
        return "clear"
    return "watch"


def assess(review, as_of, policy):
    """Return the strictest applicable result. An empty search alone is insufficient."""
    cutoff = instant(as_of)
    if (not cutoff or not isinstance(review, dict)
            or instant(review.get("checked_at")) != cutoff):
        return "pending"
    events = review.get("events")
    if not isinstance(events, list):
        return "pending"
    levels = [event_level(e, cutoff, policy) for e in events]
    if "exclude" in levels:
        return "exclude"
    if ("pending" in levels or not documented(review)
            or review.get("complete") is not True):
        return "pending"
    return "watch" if "watch" in levels else "clear"
