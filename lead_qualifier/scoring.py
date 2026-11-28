"""Scoring rubric for an inbound inquiry.

A lead is scored 0-100 across five dimensions, each with its own reasons
so the freelancer can see *why* the score is what it is:

  Budget         25  — did they name a budget, and is it realistic?
  Scope          25  — is the work described clearly enough to quote?
  Timeline       15  — is there a real deadline?
  Fit            20  — does the work match what the freelancer offers?
  Professional   15  — contact details, tone, and (minus) red flags.

Verdicts: Hot 75+, Warm 55-74, Cold 35-54, Reject under 35.
Grades: A 90+, B 75-89, C 60-74, D 45-59, F under 45.
"""

from __future__ import annotations

from .money import format_money

SEVERITY_COST = {"high": 6, "medium": 3, "low": 1}

VERDICTS = [
    (75, "Hot", "Reply today — this lead is ready to buy."),
    (55, "Warm", "Reply with qualifying questions and a quote."),
    (35, "Cold", "Reply only if you have spare time; qualify hard first."),
    (0, "Reject", "Not worth pursuing — decline politely or ignore."),
]


def grade_for(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 75:
        return "B"
    if score >= 60:
        return "C"
    if score >= 45:
        return "D"
    return "F"


def verdict_for(score: int):
    for threshold, name, advice in VERDICTS:
        if score >= threshold:
            return name, advice
    return "Reject", VERDICTS[-1][2]


def _score_budget(facts: dict, profile: dict):
    """25 points: budget stated, realistic against the profile minimum."""
    budget = facts.get("budget", {})
    reasons = []
    if not budget.get("stated"):
        if budget.get("asks_price"):
            reasons.append("No budget given — the lead asks your price first (5 pts).")
            return 5, reasons
        reasons.append("No budget mentioned at all (0 pts).")
        return 0, reasons

    amount = budget["amount"]
    basis = budget.get("basis") or "project"
    min_budget = profile.get("min_budget_minor")
    min_currency = profile.get("min_budget_currency", "USD")

    if basis == "hourly" and profile.get("min_hourly_minor"):
        hourly_min = profile["min_hourly_minor"]
        hourly_currency = profile.get("min_hourly_currency", "USD")
        if amount.currency == hourly_currency and amount.minor >= hourly_min:
            reasons.append("Hourly rate %s meets your minimum (25 pts)." % format_money(amount))
            return 25, reasons
        if amount.currency == hourly_currency and amount.minor * 2 >= hourly_min:
            reasons.append("Hourly rate %s is below your minimum but close (18 pts)." % format_money(amount))
            return 18, reasons
        reasons.append("Hourly rate %s is well below your minimum (10 pts)." % format_money(amount))
        return 10, reasons

    if budget.get("high") is not None:
        reasons.append("Budget range %s - %s given (20 pts)." % (
            format_money(amount), format_money(budget["high"])))
        base = 20
        amount = budget["high"]  # judge the range on its top end
    else:
        base = 25
        reasons.append("Budget %s stated (%s basis)." % (format_money(amount), basis))

    if min_budget and amount.currency == min_currency:
        if amount.minor >= min_budget:
            reasons.append("Budget meets your minimum (full %d pts)." % base)
            return base, reasons
        if amount.minor * 2 >= min_budget:
            points = max(10, base - 7)
            reasons.append("Budget is below your minimum but within half (%d pts)." % points)
            return points, reasons
        reasons.append("Budget is far below your minimum (10 pts).")
        return 10, reasons
    if min_budget:
        # Different currency: compare approximate USD values instead of
        # giving up — a Rs. 150,000 budget is roughly $540, above a $500 min.
        from .money import Money as _Money
        amount_usd = amount.to_usd_minor()
        min_usd = _Money(min_budget, min_currency).to_usd_minor()
        if amount_usd >= min_usd:
            reasons.append("Budget %s is about $%.0f, meeting your minimum (full %d pts)."
                           % (format_money(amount), amount_usd / 100, base))
            return base, reasons
        if amount_usd * 2 >= min_usd:
            points = max(10, base - 7)
            reasons.append("Budget %s (about $%.0f) is below your minimum but within half (%d pts)."
                           % (format_money(amount), amount_usd / 100, points))
            return points, reasons
        reasons.append("Budget %s (about $%.0f) is far below your minimum (10 pts)."
                       % (format_money(amount), amount_usd / 100))
        return 10, reasons
    return base, reasons


def _score_scope(facts: dict):
    """25 points: is the work described clearly enough to quote?"""
    words = facts.get("words", 0)
    service = facts.get("service")
    questions = facts.get("questions", 0)
    reasons = []
    if words < 15:
        reasons.append("Only %d words — almost no detail (5 pts)." % words)
        return 5, reasons
    if words < 40:
        if service:
            reasons.append("%d words and a clear service (%s) — some detail (15 pts)."
                           % (words, service))
            return 15, reasons
        reasons.append("%d words but no clear service named (12 pts)." % words)
        return 12, reasons
    if service:
        reasons.append("%d words with a clear service (%s) and detail (25 pts)."
                       % (words, service))
        return 25, reasons
    reasons.append("%d words but the service is still unclear (18 pts)." % words)
    return 18, reasons


def _score_timeline(facts: dict):
    """15 points: is there a real deadline?"""
    timeline = facts.get("timeline", {})
    kind = timeline.get("kind")
    reasons = []
    if kind == "date":
        reasons.append("Concrete deadline: %s (15 pts)." % timeline.get("label"))
        return 15, reasons
    if kind == "relative":
        days = timeline.get("days")
        if days is not None and days < 2:
            reasons.append("Deadline %s — very tight, confirm you can deliver (10 pts)."
                           % timeline.get("label"))
            return 10, reasons
        reasons.append("Timeline given: %s (12 pts)." % timeline.get("label"))
        return 12, reasons
    if kind == "asap":
        reasons.append("Only 'ASAP / urgent' — no real date (6 pts).")
        return 6, reasons
    if kind == "flexible":
        reasons.append("Flexible timeline, no rush (10 pts).")
        return 10, reasons
    reasons.append("No timeline mentioned (0 pts).")
    return 0, reasons


def _score_fit(facts: dict, profile: dict):
    """20 points: does the work match what the freelancer offers?"""
    service = facts.get("service")
    services = profile.get("services") or []
    reasons = []
    if not services:
        reasons.append("No profile services set — fit scored neutral (12 pts).")
        return 12, reasons
    if not service:
        reasons.append("No service detected — fit unclear (10 pts).")
        return 10, reasons
    offered = [s.lower() for s in services]
    if service.lower() in offered:
        reasons.append("Service (%s) is one you offer (20 pts)." % service)
        return 20, reasons
    reasons.append("Service (%s) is not in your offered services (5 pts)." % service)
    return 5, reasons


def _score_professionalism(facts: dict, flags: dict):
    """15 points: contact details, tone, minus red-flag penalties."""
    contact = facts.get("contact", {})
    points = 0
    reasons = []
    if contact.get("name"):
        points += 3
        reasons.append("Sender gave their name (+3).")
    if contact.get("email") or contact.get("phone"):
        points += 3
        reasons.append("Contact details provided (+3).")
    if contact.get("website"):
        points += 3
        reasons.append("Business / website shared (+3).")
    source = facts.get("source") or {}
    if source.get("kind") == "referral":
        points += 2
        reasons.append("Came by referral (+2).")
    text = (facts.get("text") or "").lower()
    if any(g in text for g in ("hello", "hi ", "dear ", "good morning", "good afternoon")):
        points += 2
        reasons.append("Polite greeting (+2).")
    if facts.get("questions", 0) >= 2:
        points += 2
        reasons.append("Asks clear questions about working together (+2).")
    points = min(points, 15)

    penalty = 0
    for flag in flags.get("red", []):
        penalty += SEVERITY_COST.get(flag.get("severity", "low"), 1)
    if penalty:
        reasons.append("Red flags cost %d pts: %s."
                       % (penalty, ", ".join(f["label"] for f in flags.get("red", []))))
    points = max(0, points - penalty)
    if points == 0 and not reasons:
        reasons.append("No professionalism signals found (0 pts).")
    return points, reasons


def score_lead(facts: dict, flags: dict, profile: dict):
    """Score an inquiry and return the full breakdown.

    Returns a dict with total score, grade, verdict + advice, per-dimension
    points and reasons, and the flags passed in.
    """
    dimensions = {}
    budget_pts, budget_reasons = _score_budget(facts, profile)
    dimensions["Budget"] = {"points": budget_pts, "max": 25, "reasons": budget_reasons}
    scope_pts, scope_reasons = _score_scope(facts)
    dimensions["Scope"] = {"points": scope_pts, "max": 25, "reasons": scope_reasons}
    timeline_pts, timeline_reasons = _score_timeline(facts)
    dimensions["Timeline"] = {"points": timeline_pts, "max": 15, "reasons": timeline_reasons}
    fit_pts, fit_reasons = _score_fit(facts, profile)
    dimensions["Fit"] = {"points": fit_pts, "max": 20, "reasons": fit_reasons}
    prof_pts, prof_reasons = _score_professionalism(facts, flags)
    dimensions["Professionalism"] = {"points": prof_pts, "max": 15, "reasons": prof_reasons}

    total = sum(d["points"] for d in dimensions.values())
    total = max(0, min(100, total))

    # A lead carrying a high-severity red flag (free work, pay-when-paid,
    # unlimited revisions, IP grab) can never be Hot or Warm, no matter how
    # good the rest of the message looks — the risk outweighs the score.
    high_flags = [f for f in flags.get("red", []) if f.get("severity") == "high"]
    if high_flags and total > 54:
        total = 54
        dimensions["Professionalism"]["reasons"].append(
            "Score capped at 54: a high-severity red flag (%s) blocks a Hot/Warm verdict."
            % ", ".join(f["label"] for f in high_flags))

    grade = grade_for(total)
    verdict, advice = verdict_for(total)
    return {
        "score": total,
        "grade": grade,
        "verdict": verdict,
        "advice": advice,
        "dimensions": dimensions,
        "red_flags": flags.get("red", []),
        "green_flags": flags.get("green", []),
    }
