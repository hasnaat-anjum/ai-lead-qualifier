"""Reply drafts for a scored lead.

Three tones for Hot / Warm / Cold leads, plus a polite decline for Reject
leads. Every draft is built only from facts the extractor actually found —
never invented details. Missing facts become "questions to ask" instead of
guesses, so the freelancer's first reply also finishes qualifying the lead.
"""

from __future__ import annotations

from .money import format_money


def questions_to_ask(facts: dict, profile: dict):
    """Build the list of qualifying questions from what is still missing."""
    budget = facts.get("budget", {})
    timeline = facts.get("timeline", {})
    contact = facts.get("contact", {})
    questions = []

    if not budget.get("stated"):
        questions.append("What budget have you set aside for this project?")
    elif budget.get("high") is None and profile.get("min_budget_minor"):
        amount = budget["amount"]
        if amount.currency == profile.get("min_budget_currency", "USD") \
                and amount.minor < profile["min_budget_minor"]:
            questions.append(
                "Your budget of %s is below my usual minimum — is there room to adjust it, "
                "or should we reduce the scope to fit?" % format_money(amount))
    if not facts.get("service"):
        questions.append("Could you tell me exactly what you need built or delivered?")
    if facts.get("words", 0) < 40:
        questions.append("Could you share a few more details about the project — what it should do, "
                         "and what a finished result looks like?")
    if not timeline.get("stated"):
        questions.append("When do you need this finished?")
    if not contact.get("name"):
        questions.append("May I have your name and the best way to reach you?")
    if not facts.get("source"):
        questions.append("How did you find me?")
    return questions


def _greeting(facts: dict):
    name = (facts.get("contact") or {}).get("name")
    return "Hi %s," % name.split()[0] if name else "Hi there,"


def _service_line(facts: dict):
    service = facts.get("service")
    if service:
        return "your %s project" % service.lower()
    return "your project"


def _budget_line(facts: dict):
    budget = facts.get("budget", {})
    if budget.get("stated"):
        if budget.get("high") is not None:
            return "a budget of %s - %s" % (
                format_money(budget["amount"]), format_money(budget["high"]))
        return "a budget of %s" % format_money(budget["amount"])
    return None


def _timeline_line(facts: dict):
    timeline = facts.get("timeline", {})
    if timeline.get("stated"):
        return "a deadline of %s" % timeline.get("label")
    return None


def _signoff(profile: dict):
    name = profile.get("name") or "Hasnaat Anjum"
    return "Best regards,\n%s" % name


def draft_reply(facts: dict, result: dict, profile: dict, tone: str = "professional"):
    """Draft the first reply to a lead in the requested tone.

    Tones: "professional", "friendly", "short". Reject leads get a polite
    decline draft instead (tone still applies to its wording).
    """
    verdict = result.get("verdict", "Cold")
    name = profile.get("name") or "Hasnaat Anjum"
    questions = questions_to_ask(facts, profile)
    greeting = _greeting(facts)
    service_line = _service_line(facts)

    if verdict == "Reject":
        return _decline_draft(facts, result, profile, tone)

    details = []
    budget_line = _budget_line(facts)
    if budget_line:
        details.append("You mentioned %s." % budget_line)
    timeline_line = _timeline_line(facts)
    if timeline_line:
        details.append("You mentioned %s." % timeline_line)
    detail_text = " ".join(details)

    if tone == "short":
        lines = [greeting,
                 "Thanks for reaching out about %s." % service_line]
        if detail_text:
            lines.append(detail_text)
        if questions:
            lines.append("Quick question: %s" % questions[0])
        lines.append("Happy to help if the fit is right — let me know.")
        lines.append(_signoff(profile))
        return "\n\n".join(lines)

    if tone == "friendly":
        lines = [greeting,
                 "Thanks so much for getting in touch about %s — I'd love to help." % service_line]
        if detail_text:
            lines.append(detail_text)
        lines.append("Before I send over a quote, could you help me with a couple of quick things?")
        for question in questions[:3]:
            lines.append("- %s" % question)
        if not questions:
            lines.append("Everything I need is in your message, so I'll put a quote together and send it over.")
        lines.append("Once I have that, I'll send you a clear quote and a start date.")
        lines.append(_signoff(profile))
        return "\n\n".join(lines)

    # professional (default)
    lines = [greeting,
             "Thank you for contacting me about %s." % service_line]
    if detail_text:
        lines.append(detail_text)
    if questions:
        lines.append("To prepare an accurate quote, could you please share the following?")
        for question in questions[:4]:
            lines.append("- %s" % question)
    else:
        lines.append("Your message covers everything I need, so I will prepare a quote and share it shortly.")
    booking = profile.get("booking_link")
    if booking:
        lines.append("If a quick call is easier, you can book a time here: %s" % booking)
    lines.append("I look forward to working with you.")
    lines.append(_signoff(profile))
    return "\n\n".join(lines)


def _decline_draft(facts: dict, result: dict, profile: dict, tone: str):
    """A polite decline that keeps the door open for better-fit work."""
    greeting = _greeting(facts)
    reasons = [f["label"] for f in result.get("red_flags", []) if f.get("severity") == "high"]
    reason_text = ""
    if reasons:
        reason_text = " At the moment I am not able to take on work of this kind (%s)." % (
            ", ".join(r.lower() for r in reasons[:2]))
    if tone == "short":
        return "\n\n".join([
            greeting,
            "Thanks for thinking of me.%s" % reason_text,
            "I wish you the best finding the right person for this.",
            _signoff(profile),
        ])
    if tone == "friendly":
        return "\n\n".join([
            greeting,
            "Thanks so much for reaching out — I really appreciate you thinking of me.%s"
            % reason_text,
            "If your budget or timeline changes, or if you have a different project that fits "
            "what I do, please do get back in touch.",
            _signoff(profile),
        ])
    return "\n\n".join([
        greeting,
        "Thank you for contacting me.%s" % reason_text,
        "I am not the right fit for this project, so I will have to pass on this occasion. "
        "If you have future work that matches my services, please feel free to reach out.",
        _signoff(profile),
    ])
