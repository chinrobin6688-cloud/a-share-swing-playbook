"""A102 and A103 offline review of point-in-time evidence. No quotes, orders or live ranking.

Pass only audited inputs. None means unknown. Percent ratios use fractions unless
the input has an explicit unit. Raw evidence and cutoffs belong in the source log.
"""
import json
import math
from pathlib import Path
from statistics import fmean

if __package__:
    from .international import assess as international_level
else:
    from international import assess as international_level

CONFIG = json.loads((Path(__file__).resolve().parents[1] / "PARAMETERS.json").read_text())
C = CONFIG["review_a102"]


def finite(value):
    return type(value) in (float, int) and math.isfinite(value)


def checks(mapping, names):
    values = [mapping.get(name) for name in names]
    if any(v is not None and type(v) is not bool for v in values):
        raise ValueError("checks must be true, false or null")
    return values


def fraction(values):
    if not values or None in values:
        return None
    return sum(values) / len(values)


def weighted(parts, weights):
    if any(parts.get(k) is None for k in weights):
        return None
    return math.fsum(parts[k] * w for k, w in weights.items())


def industry_score(evidence):
    """Six independent dimensions. A partial rank is never a full ranking."""
    weights = C["leader_weights"]
    if any(evidence.get(k) is not True for k in
           ("comparable", "company_source", "peer_source", "risk_clear")):
        return None
    parts = {k: evidence.get(k) for k in weights}
    if any(not finite(v) or v not in (0, 0.5, 1) for v in parts.values()):
        return None
    return weighted(parts, weights)


def lane(flags):
    """Scan each lane independently. Unknown higher-priority flag blocks assignment."""
    for k in ("fading", "accelerating", "continuing", "starting", "preparing"):
        v = checks(flags, [k])[0]
        if v is None:
            return None
        if v:
            return k
    return "unconfirmed"


def expansion(*, gates, other_rules, breaches, first_breakout, intact, fading):
    """A single breached price cap can enter a separate counterfactual only."""
    if gates != "pass" or other_rules is not True or fading is not False:
        return False
    return (first_breakout is True and intact is True and
            isinstance(breaches, (tuple, list)) and len(breaches) == 1 and
            breaches[0] in {"day", "three", "five", "ten", "ma20_upper"})


def volume_evidence(phase, signals, *, for_score=False):
    """Return positive count / applicable count. Never impute a missing check."""
    allowed = {"base", "pullback", "restart", "near", "breakout", "accelerating"}
    if phase not in allowed:
        return None
    names = list(C["volume_checks"])
    if for_score or phase not in ("pullback", "restart"):
        names.remove("volume_hold")
    return fraction(checks(signals, names))


def benefit(flags):
    for grade, key in zip("SABCD", ("profit_and_orders", "delivered_revenue",
                                    "validated", "pilot", "indirect")):
        v = checks(flags, [key])[0]
        if v is None:
            return None
        if v:
            return grade
    return None


def heat(values):
    """0..100 crowding diagnostic. First 3 ATR distances are nonnegative."""
    if values is None:
        return None
    out = {}
    for name in C["heat_inputs"]:
        x = values.get(name)
        if not finite(x) or x < 0:
            return None
        if name in ("runup_atr", "support_atr", "stretch_atr"):
            x = x / (1 + x)
        elif x > 1:
            return None
        out[name] = x
    return 100 * fmean(out.values())


def space(anchor, support, peak):
    """Observed distances, not price targets. None = no defensible comparison."""
    if not all(finite(x) and x > 0 for x in (anchor, support)) or support >= anchor:
        return None
    downside = (anchor - support) / anchor
    known = finite(peak) and peak > anchor
    return {"downside": downside, "upside": (peak - anchor) / anchor if known else None,
            "ratio": (peak - anchor) / (anchor - support) if known else None}


def window(setup, event_day=None):
    if setup == "event":
        if type(event_day) is not int or event_day < 1:
            return None
        if event_day > 15:
            return "long_term"
        return (event_day, event_day)
    times = C["windows_by_setup"].get(setup)
    return tuple(times) if times else None


def effective_gate(row):
    """Combine point-in-time international evidence with all existing checks."""
    policy = CONFIG["international_risk_a103"]
    review = row.get("international")
    level = international_level(review, row.get("as_of"), policy)
    decision = policy["gate_status"][level]
    base = row.get("gate")
    if base == "excluded" or decision == "excluded":
        return "excluded"
    if base != "pass" or decision != "pass":
        return "pending"
    # Do not override a previously recorded block or an inconsistent summary.
    if review.get("level", level) != level or review.get("status", "pass") != "pass":
        return "pending"
    return "pass"


def shadow_score(row):
    """Return diagnostic components only. No rank change, qualification or order."""
    if (effective_gate(row) != "pass" or row.get("research_ok") is not True
            or row.get("reference_only") or row.get("experiment_only")):
        return None
    b = benefit(row.get("benefit", {}))
    if b in (None, "D"):
        return None
    tests = {
        "sector": ("trend", "breadth", "industry_driver"),
        "setup": ("structure", "volume_phase", "support_held"),
        "earnings": ("core_profit", "core_improving", "forward"),
        "space": C["space_axes"],
        "relative": ("beats_sector5", "beats_market5"),
        "catalyst": ("fresh", "unrealized"),
    }
    parts = {k: fraction(checks(row.get(k, {}), fields)) for k, fields in tests.items()}
    signals = row.get("signals", {})
    phase = row.get("phase")
    if phase in ("pullback", "restart"):
        hold = signals.get("volume_hold")
        if type(hold) is not bool:
            return None
        setup = row.get("setup", {})
        if hold is False and setup.get("volume_phase") and setup.get("support_held"):
            return None
    if phase == "accelerating" and row.get("setup", {}).get("volume_phase") is True:
        return None
    parts["volume"] = volume_evidence(phase, signals, for_score=True)
    parts["benefit"] = C["benefit_points"][b] / C["score_weights"]["benefit"]
    total = weighted(parts, C["score_weights"])
    if total is None:
        return None
    grade = next(k for k, v in C["grade_min"].items() if total >= v)
    return {"score": total, "grade": grade, "fractions": parts}


def delivery(rows, *, market="grey"):
    """One consolidated point-in-time row per code, including all its roles."""
    groups = {k: [] for k in (*C["output_priority"], "background", "pending", "excluded")}
    limit = {"green": 3, "yellow": 1}.get(market, 0)
    seen = set()
    for row in rows:
        code = row["code"]
        if code in seen:
            raise ValueError("consolidate all roles for a code before delivery")
        seen.add(code)
        gate = effective_gate(row)
        if gate == "excluded":
            group = "excluded"
        elif gate != "pass":
            group = "pending"
        elif row.get("experiment_only") is True or row.get("reference_only") is True:
            group = "background"
        elif row.get("formal") is True and limit and row.get("market_permits") is True:
            group = "formal"
        elif row.get("research_ok") is not True:
            group = "background"
        elif row.get("overheated") is True or row.get("strength_only") is True:
            group = "strength"
        elif row.get("priority") is True and row.get("overheated") is False:
            group = "priority"
        else:
            group = "research"
        groups[group].append(code)
    if len(groups["formal"]) > limit:
        raise ValueError("formal limit exceeded")
    if len(groups["priority"]) > C["shadow"]["max_names"]:
        raise ValueError("only pass the verified priority subset")
    n = sum(len(groups[k]) for k in C["output_priority"])
    return {"groups": groups, "unique": n,
            "shortfall": max(0, CONFIG["research_delivery"]["minimum_unique_stocks"] - n)}


def cohorts(rows):
    """Input already ordered by the frozen J tie-breaks. Do not reorder in hindsight."""
    pool = [r for r in rows if effective_gate(r) == "pass" and r.get("qualified_B") is True
            and not r.get("reference_only") and not r.get("experiment_only")
            and finite(r.get("J"))]
    if len({r["code"] for r in pool}) != len(pool):
        raise ValueError("duplicate code")
    if any(a["J"] < b["J"] for a, b in zip(pool, pool[1:])):
        raise ValueError("J order required")
    n = C["shadow"]["max_names"]
    base = [r["code"] for r in pool[:n]]
    variant = [r["code"] for r in pool if any(
        r.get("patterns", {}).get(p) == "pass" for p in CONFIG["swing_v100"]["pattern_priority"])][:n]
    return base, variant


def paired_excess(base, variant, excess):
    if not base or len(base) != len(variant):
        return None
    if not all(finite(excess.get(k)) for k in base + variant):
        return None
    return fmean(excess[k] for k in variant) - fmean(excess[k] for k in base)


def drawdown(closes, days):
    if days not in C["review_days"] or len(closes) != days + 1:
        return None
    if any(not finite(x) or x <= 0 for x in closes):
        return None
    high, worst = closes[0], 0.0
    for close in closes:
        high = max(high, close)
        worst = max(worst, 1 - close / high)
    return worst


def daily_signals(bars, *, support, late_support, breakout_volume=None, after_volume=None,
                  restart=False, consolidation=None, pre_consolidation=None):
    """D-9..D chronological, aligned, adjusted. sector and market are daily returns."""
    if len(bars) != 10:
        raise ValueError("ten consecutive verified sessions including D required")
    if not all(finite(b.get(k)) and b[k] > 0 for b in bars
               for k in ("open", "high", "low", "close", "prev", "ma10", "volume", "amount")):
        raise ValueError("invalid bar")
    if any(not b["low"] <= min(b["open"], b["close"]) <=
           max(b["open"], b["close"]) <= b["high"] for b in bars):
        raise ValueError("bar prices out of order")
    if any(a["close"] != b["prev"] for a, b in zip(bars, bars[1:])):
        raise ValueError("inconsistent adjusted series")
    if late_support is not None and type(late_support) is not bool:
        raise ValueError("late_support must be true, false or null")
    up = [b["volume"] for b in bars if b["close"] > b["prev"]]
    down = [b["volume"] for b in bars if b["close"] < b["prev"]]
    five = bars[-5:]
    def relative(key, support_test=False):
        if not all(finite(b.get(key)) for b in five):
            return None
        negative = [b for b in five if b[key] < 0]
        if not negative:
            return False
        if support_test:
            if not finite(support) or support <= 0:
                return None
            return all(b["close"] >= support for b in negative)
        return fmean((b["close"] - b["prev"]) / b["prev"] - b[key]
                     for b in negative) > 0
    hold = None
    if restart:
        if all(finite(x) and x > 0 for x in (consolidation, pre_consolidation, support)):
            hold = consolidation < pre_consolidation and bars[-1]["close"] >= support
    elif all(finite(x) and x > 0 for x in (breakout_volume, after_volume, support)):
        hold = 10 * after_volume <= 7 * breakout_volume and bars[-1]["close"] >= support
    multiple = fmean(b["amount"] for b in five) / fmean(b["amount"] for b in bars[:5])
    return dict(up_volume=bool(up and down) and fmean(up) > fmean(down),
                higher_lows=min(b["low"] for b in five) > min(b["low"] for b in bars[:5]),
                market_resilience=relative("market"),
                sector_support=relative("sector", True),
                reclaims=sum(b["low"] <= b["ma10"] <= b["close"] for b in five) >= 2,
                volume_hold=hold,
                amount_support=(multiple > 1 and bars[4]["close"] <= bars[-1]["close"]
                                <= 1.12 * bars[4]["close"]),
                late_support=late_support)


def phase_volume(phase, *, v5=None, recent3=None, prior5=None, breakout_volume=None,
                 after_volume=None, breakout_v5=None):
    """A quiet pullback has its own denominator and is not a weak breakout."""
    def valid(*args):
        return all(finite(x) and x > 0 for x in args)
    if phase == "base":
        return recent3 < prior5 if valid(recent3, prior5) else None
    if phase == "pullback":
        if valid(breakout_volume, after_volume, breakout_v5):
            return breakout_v5 >= 1.5 and 10 * after_volume <= 7 * breakout_volume
    if phase in ("breakout", "restart") and valid(v5):
        return v5 >= 1.5
    if phase == "near" and valid(v5):
        return 1.2 <= v5 <= 2.5
    if phase == "accelerating":
        return False
    return None


def congestion_inputs(*, close, high60, low60, start, support, ma20, atr14,
                      amount, prior_amounts, prior_closes, breadth_then, breadth_now,
                      weaker_leaders):
    """Last 120 bars before D plus high/low of the 60 ending on D."""
    if (not all(finite(x) and x > 0 for x in (close, high60, low60, start, support,
                                              ma20, atr14, amount))
            or not low60 <= close <= high60 or low60 == high60 or close <= support
            or len(prior_amounts) != 120 or len(prior_closes) != 120
            or not all(finite(x) and x > 0 for x in [*prior_amounts, *prior_closes])
            or not all(finite(x) and 0 <= x <= 1 for x in (breadth_then, breadth_now))
            or not weaker_leaders or not all(type(x) is bool for x in weaker_leaders)):
        return None
    density = sum(a for a, p in zip(prior_amounts, prior_closes)
                  if close < p and p * 10 <= close * 11) / sum(prior_amounts)
    pct = sum((a < amount) + .5 * (a == amount) for a in prior_amounts[-60:]) / 60
    return dict(position60=(close - low60) / (high60 - low60),
                runup_atr=max(0, close - start) / atr14,
                support_atr=(close - support) / atr14,
                stretch_atr=max(0, close - ma20) / atr14,
                amount_rank=pct, overhead=density,
                breadth_loss=max(0, breadth_then - breadth_now),
                leaders_weak=fmean(weaker_leaders))


def score_pair(rows):
    """Restrict both lists to the identical scorable subset. Preserve original J ties."""
    cohorts(rows)  # validate qualified codes and existing order
    scores = {}
    for r in rows:
        if r.get("qualified_B") is True and finite(r.get("J")):
            result = shadow_score(r)
            if result is not None:
                scores[r["code"]] = result["score"]
    n = C["shadow"]["max_names"]
    return list(scores)[:n], sorted(scores, key=scores.get, reverse=True)[:n]


def cap_breaches(day, three, five, ten, ma20_distance, *, validated_n2=False):
    """Percentage points, unrounded, for upper caps only. Other gates stay upstream."""
    data = dict(day=day, three=three, five=five, ten=ten, ma20_upper=ma20_distance)
    if not all(finite(v) for v in data.values()):
        return None
    caps = dict(day=5, three=10 if validated_n2 is True else 8, five=12, ten=20, ma20_upper=8)
    return [k for k, v in data.items() if v > caps[k]]


def late_check(sessions):
    """Five aligned (last-30m stock return, sector return, close, VWAP) tuples."""
    if len(sessions) != 5:
        return None
    if any(len(t) != 4 or not all(finite(x) for x in t) or min(t[2:]) <= 0 for t in sessions):
        return None
    return sum(ret > sector and close >= vwap for ret, sector, close, vwap in sessions) >= 2
