"""Red-flag and green-flag detection for inbound inquiries.

Every flag is a small rule: a list of whole-word / whole-phrase patterns,
a severity, a plain-English explanation, and what to do about it. Patterns
are matched on word boundaries so "replied" never trips a "lied" rule —
the same lesson the AI Review Responder build taught us.

A flag fires with the exact snippet that triggered it, so the freelancer
can see *why* the tool is worried instead of taking a score on trust.
"""

from __future__ import annotations

import re

# (flag id, severity, label, explanation, what-to-do, [patterns])
# Severity: "high" costs the most score, "medium" less, "low" least.
RED_FLAGS = [
    ("free_work", "high", "Wants free work / exposure",
     "The lead offers exposure or future work instead of payment.",
     "Ask for the budget before any work, or decline politely.",
     [r"\bfor (?:free|exposure)\b", r"\bexposure\b", r"\bno (?:pay|payment)\b",
      r"\bdo it for free\b", r"\bwork for free\b", r"\b unpaid\b",
      r"\bgreat exposure\b", r"\bfor the exposure\b"]),
    ("spec_work", "high", "Asks for free sample / spec work",
     "The lead wants finished work before paying, to 'test' you.",
     "Offer a paid trial or a portfolio review instead.",
     [r"\bfree sample\b", r"\bspec work\b", r"\btest (?:task|project|design)\b",
      r"\bdo a (?:small )?(?:sample|trial|test) (?:first|for us)\b",
      r"\bprove yourself\b", r"\bshow us what you can do\b"]),
    ("pay_when_paid", "high", "Payment depends on their client paying",
     "You only get paid if their client pays them — you carry their risk.",
     "Ask for payment terms tied to delivery, not their cashflow.",
     [r"\bpay (?:you )?when (?:we|i) get paid\b", r"\bafter (?:our|my) client pays\b",
      r"\bpaid (?:once|when) (?:the|our|my) client\b", r"\bpayment (?:is )?contingent\b"]),
    ("no_budget_yet", "medium", "No budget, asks your price first",
     "The lead gives no budget and asks you to name a price blind.",
     "Ask for their budget range before quoting.",
     [r"\bwhat(?:'?s| is) your (?:price|rate|charge)\b", r"\bhow much do you charge\b",
      r"\bgive me your best price\b", r"\bsend me your price\b",
      r"\bwhat would you charge\b"]),
    ("unlimited_revisions", "high", "Unlimited revisions",
     "The lead expects endless changes for one fixed price.",
     "Cap revisions in the quote (e.g. 2 rounds included).",
     [r"\bunlimited revisions\b", r"\brevisions until (?:we are|i am|i['’]m) (?:happy|satisfied)\b",
      r"\bkeep revising until\b", r"\buntil (?:we are|i am) satisfied\b"]),
    ("rush_no_budget", "medium", "Rush job with no budget mentioned",
     "Urgent deadline, but nothing about what they will pay for the rush.",
     "Quote a rush fee and confirm the budget first.",
     [r"\burgent\b", r"\basap\b", r"\bneed (?:it|this) (?:today|tomorrow|tonight)\b",
      r"\bright away\b", r"\bimmediately\b"]),
    ("price_haggle", "medium", "Haggling on price before scope",
     "The lead pushes the price down before the work is even defined.",
     "Hold your rate; offer a smaller scope instead of a lower price.",
     [r"\btoo expensive\b", r"\btoo high\b", r"\bcan you do (?:it )?cheaper\b",
      r"\blower your (?:price|rate)\b", r"\btoo costly\b", r"\bbring (?:the )?price down\b",
      r"\bdiscount\b"]),
    ("vague_oneliner", "medium", "Very vague one-liner",
     "Almost no detail about the work — hard to quote or trust.",
     "Ask for scope, budget and deadline before replying in full.",
     []),  # handled by word count, not patterns
    ("no_contact", "low", "No name or contact details",
     "The lead left no name, email or phone — hard to follow up.",
     "Ask for their name and best contact in the first reply.",
     []),  # handled by extraction, not patterns
    ("available_247", "medium", "Expects 24/7 availability",
     "The lead wants you on call around the clock.",
     "Set your working hours in the reply.",
     [r"\b24/7\b", r"\bavailable (?:all|any) time\b", r"\bon call\b",
      r"\breply (?:instantly|immediately|within minutes)\b"]),
    ("ip_grab", "high", "Wants all rights before payment",
     "The lead wants full ownership/IP transferred before you are paid.",
     "Transfer rights on payment, not before.",
     [r"\bfull (?:rights|ownership) (?:before|up ?front)\b",
      r"\btransfer (?:all )?(?:rights|ip|ownership)\b",
      r"\ball (?:rights|ip) (?:to|belong to) (?:us|me|the client)\b"]),
    ("nda_first", "low", "Wants NDA signed before any discussion",
     "An NDA before a first call is unusual for small freelance work.",
     "Offer to sign an NDA after the first scoping call.",
     [r"\bsign (?:an? )?nda (?:first|before)\b", r"\bnda before (?:we|i) (?:talk|discuss)\b"]),
    ("shouting", "low", "Message is mostly in capitals",
     "All-caps messages often mean a frustrated or careless sender.",
     "Stay professional; judge the reply on its content.",
     []),  # handled by caps ratio, not patterns
    ("quick_easy", "low", "Calls the work quick / easy / small",
     "Downplaying the work usually precedes a low offer.",
     "Quote on the real scope, not their label for it.",
     [r"\bquick (?:job|task|work)\b", r"\beasy (?:job|task|work)\b",
      r"\bjust a small (?:job|task|thing)\b", r"\b5[- ]minute (?:job|task)\b",
      r"\bsimple (?:job|task)\b"]),
    ("pay_after_delivery", "medium", "Pay only after delivery, no milestone",
     "Full payment only after delivery, with no deposit or milestone.",
     "Ask for a deposit (e.g. 50% upfront) in the reply.",
     [r"\bpay (?:you )?after (?:delivery|completion|the work is done)\b",
      r"\bno (?:upfront|advance|deposit)\b", r"\bpayment on delivery\b"]),
]

# (flag id, label, explanation, [patterns])
GREEN_FLAGS = [
    ("budget_stated", "Budget stated",
     "The lead named a budget, so you can quote against a real number.",
     []),  # handled by extraction
    ("deadline_stated", "Deadline stated",
     "The lead gave a real deadline, so the timeline is clear.",
     []),  # handled by extraction
    ("referral", "Came by referral",
     "Someone recommended you — referred leads close far more often.",
     [r"\breferred by\b", r"\brecommended by\b", r"\bmy friend\b",
      r"\bmy colleague\b"]),
    ("specific_scope", "Specific deliverables named",
     "The lead described concrete deliverables, not just 'a website'.",
     []),  # handled by word count + service detection
    ("company_given", "Company / website given",
     "The lead shared their business or website — easy to verify.",
     []),  # handled by extraction
    ("long_term", "Long-term / ongoing work",
     "The lead wants an ongoing relationship, not a one-off.",
     [r"\blong[- ]term\b", r"\bongoing\b", r"\bmonthly\b", r"\bretainer\b",
      r"\bregular work\b"]),
    ("decision_maker", "Sender is the decision-maker",
     "The sender owns the decision, so no long approval chain.",
     [r"\bi['’]?m the (?:founder|owner|ceo|manager|director)\b",
      r"\bi run (?:a|the|my)\b", r"\bmy (?:company|business|startup)\b"]),
    ("previous_work", "Checked your previous work",
     "The lead looked at your portfolio before writing.",
     [r"\bsaw your (?:work|portfolio|projects?)\b", r"\bloved your\b",
      r"\bimpressed by your\b", r"\byour (?:work|portfolio) (?:looks|is)\b"]),
]


def _snippet(text: str, match: re.Match) -> str:
    """Return a short context window around a regex match."""
    start = max(0, match.start() - 25)
    end = min(len(text), match.end() + 25)
    snippet = text[start:end].replace("\n", " ").strip()
    if start > 0:
        snippet = "…" + snippet
    if end < len(text):
        snippet = snippet + "…"
    return snippet


def _caps_ratio(text: str) -> float:
    letters = [ch for ch in text if ch.isalpha()]
    if len(letters) < 20:
        return 0.0
    upper = sum(1 for ch in letters if ch.isupper())
    return upper / len(letters)


def detect_flags(facts: dict):
    """Detect red and green flags for an inquiry's facts.

    Returns {"red": [...], "green": [...]} where each flag is a dict with
    id, severity (red only), label, explanation, action (red only) and
    evidence (the snippet that triggered it, or None for derived flags).
    """
    text = facts.get("text", "") or ""
    red = []
    green = []

    for flag_id, severity, label, explanation, action, patterns in RED_FLAGS:
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                red.append({
                    "id": flag_id, "severity": severity, "label": label,
                    "explanation": explanation, "action": action,
                    "evidence": _snippet(text, match),
                })
                break  # one hit per flag is enough

    # Derived red flags (no regex patterns).
    if facts.get("words", 0) < 15:
        red.append({
            "id": "vague_oneliner", "severity": "medium",
            "label": "Very vague one-liner",
            "explanation": "Almost no detail about the work — hard to quote or trust.",
            "action": "Ask for scope, budget and deadline before replying in full.",
            "evidence": None,
        })
    contact = facts.get("contact", {})
    if not contact.get("name") and not contact.get("email") and not contact.get("phone"):
        red.append({
            "id": "no_contact", "severity": "low",
            "label": "No name or contact details",
            "explanation": "The lead left no name, email or phone — hard to follow up.",
            "action": "Ask for their name and best contact in the first reply.",
            "evidence": None,
        })
    if _caps_ratio(text) > 0.6:
        red.append({
            "id": "shouting", "severity": "low",
            "label": "Message is mostly in capitals",
            "explanation": "All-caps messages often mean a frustrated or careless sender.",
            "action": "Stay professional; judge the reply on its content.",
            "evidence": None,
        })

    # "Rush with no budget" only counts when the budget really is missing.
    if any(f["id"] == "rush_no_budget" for f in red) and facts.get("budget", {}).get("stated"):
        red = [f for f in red if f["id"] != "rush_no_budget"]

    for flag_id, label, explanation, patterns in GREEN_FLAGS:
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                green.append({
                    "id": flag_id, "label": label, "explanation": explanation,
                    "evidence": _snippet(text, match),
                })
                break

    # Derived green flags.
    if facts.get("budget", {}).get("stated"):
        green.append({"id": "budget_stated", "label": "Budget stated",
                      "explanation": "The lead named a budget, so you can quote against a real number.",
                      "evidence": None})
    if facts.get("timeline", {}).get("kind") in ("date", "relative"):
        green.append({"id": "deadline_stated", "label": "Deadline stated",
                      "explanation": "The lead gave a real deadline, so the timeline is clear.",
                      "evidence": None})
    if facts.get("contact", {}).get("website"):
        green.append({"id": "company_given", "label": "Company / website given",
                      "explanation": "The lead shared their business or website — easy to verify.",
                      "evidence": None})
    if facts.get("words", 0) >= 40 and facts.get("service"):
        green.append({"id": "specific_scope", "label": "Specific deliverables named",
                      "explanation": "The lead described concrete deliverables, not just 'a website'.",
                      "evidence": None})

    return {"red": red, "green": green}
