"""Extract structured facts from a raw inbound inquiry.

Everything here is deterministic pattern matching — no model, no API key,
no network. The extractor pulls out the facts a freelancer actually needs
to judge a lead: budget, timeline, who sent it, what service they want,
and where they came from. Anything it cannot find is reported as missing
rather than guessed, because a missing fact is itself a signal (it becomes
a question to ask the lead).
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from .money import Money, parse_money, parse_money_range

# ---------------------------------------------------------------------------
# Service catalogue: what the freelancer offers, and the words clients use
# for each service. The first service whose keywords match wins; matching
# is whole-word so "seo" does not fire inside another word.
# ---------------------------------------------------------------------------

SERVICES = {
    "Website Development": [
        "website", "web design", "web app", "web application", "landing page",
        "ecommerce", "e-commerce", "shopify", "wordpress",
        "web development", "site redesign", "redesign my site",
    ],
    "SEO": [
        "seo", "search ranking", "google ranking", "rank on google",
        "backlink", "keyword ranking", "search engine optimisation",
        "search engine optimization",
    ],
    "Logo & Branding": [
        "logo", "brand identity", "branding", "brand design",
    ],
    "Social Media Marketing": [
        "social media", "instagram", "facebook ads", "tiktok", "content calendar",
        "social media marketing", "manage my instagram",
    ],
    "Video Editing": [
        "video edit", "video editing", "reels", "youtube video", "shorts",
    ],
    "eBay & Marketplace": [
        "ebay", "product listing", "dropshipping", "marketplace", "etsy",
        "amazon listing", "store setup",
    ],
    "Graphic Design": [
        "flyer", "poster", "banner design", "thumbnail", "graphic design",
        "business card",
    ],
    "Copywriting": [
        "copywriting", "blog writing", "article writing", "product description",
        "sales copy",
    ],
    "AI Automation": [
        "automation", "chatbot", "ai agent", "workflow automation",
        "ai automation",
    ],
    "Digital Marketing": [
        "digital marketing", "google ads", "ppc", "ad campaign", "marketing",
    ],
}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
URL_RE = re.compile(r"(?:https?://)?(?:www\.)?[A-Za-z0-9-]+\.[A-Za-z]{2,}(?:/[^\s]*)?")
PHONE_RE = re.compile(r"\+?\d[\d\s().-]{7,}\d")

# "My name is X", "I'm X", "Hi, I'm X" — X is 1-3 capitalised words.
_NAME_RES = [
    re.compile(r"\bmy name is\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})"),
    re.compile(r"\bI am\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})"),
    re.compile(r"\bI['\u2019]m\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})"),
    re.compile(r"\bthis is\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\b"),
]

# Common words that look like names after "I am" but are not.
_NON_NAMES = {
    "interested", "looking", "writing", "reaching", "hoping", "planning",
    "starting", "building", "working", "based", "currently", "trying",
    "happy", "excited", "ready", "available", "keen", "eager", "new",
}

# How the lead found the freelancer.
_SOURCE_PATTERNS = [
    (r"referred by\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})", "referral"),
    (r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\s+referred (?:me|us)\b", "referral"),
    (r"recommended by\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})", "referral"),
    (r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}),?\s+recommended (?:you|me)\b", "referral"),
    (r"\breferral\b", "referral"),
    (r"found you on\s+([A-Za-z]+)", "platform"),
    (r"saw your (?:profile|gig|work) on\s+([A-Za-z]+)", "platform"),
    (r"on\s+(fiverr|upwork|linkedin|facebook|instagram|peopleperhour)", "platform"),
    (r"your website", "website"),
    (r"google", "google search"),
]

_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8,
    "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}

_WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}


def _word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9']+", text or ""))


def _whole_word(text: str, phrase: str) -> bool:
    return re.search(r"\b" + re.escape(phrase) + r"\b", text, re.IGNORECASE) is not None


def extract_budget(text: str):
    """Extract the budget from an inquiry.

    Returns a dict with:
      stated (bool), amount (Money or None), high (Money or None for ranges),
      basis ("project" | "hourly" | None), raw (the matched snippet).
    """
    lowered = (text or "").lower()
    basis = None
    if re.search(r"\bper hour\b|\bhourly\b|/hr\b|/hour\b", lowered):
        basis = "hourly"
    elif re.search(r"\bper (project|job|month|week)\b|\bfixed price\b|\bflat rate\b", lowered):
        basis = "project"
    else:
        # A stated budget with no basis phrase is a project budget.
        basis = "project"

    range_match = parse_money_range(text or "")
    if range_match:
        low, high = range_match
        return {"stated": True, "amount": low, "high": high, "basis": basis,
                "raw": "%s - %s" % (low, high)}

    money = parse_money(text or "")
    if money is not None:
        return {"stated": True, "amount": money, "high": None, "basis": basis,
                "raw": str(money)}

    # "My budget is 500" with no currency sign — only accept when the word
    # "budget" is right next to the number, so stray years/dates are ignored.
    bare = re.search(r"\bbudget\s*(?:is|:|of)?\s*\$?\s*(\d[\d,]*\.?\d*)([kKmM])?\b",
                     text or "", re.IGNORECASE)
    if bare:
        value = float(bare.group(1).replace(",", ""))
        if bare.group(2):
            value *= 1000 if bare.group(2).lower() == "k" else 1_000_000
        return {"stated": True, "amount": Money.from_major(value, "USD"),
                "high": None, "basis": basis, "raw": bare.group(0).strip()}

    # The lead asks the freelancer's price instead of stating a budget.
    if re.search(r"\b(what'?s|what is|how much|your (price|rate|charges|pricing|fees))\b",
                 lowered):
        return {"stated": False, "amount": None, "high": None, "basis": basis,
                "raw": None, "asks_price": True}

    return {"stated": False, "amount": None, "high": None, "basis": basis,
            "raw": None, "asks_price": False}


def extract_timeline(text: str, ref: date | None = None):
    """Extract the deadline / timeline from an inquiry.

    Returns a dict with: stated (bool), kind ("date" | "relative" | "asap" |
    "flexible" | None), label (human-readable), due (a date or None),
    days (days from *ref* until due, or None).
    """
    ref = ref or date.today()
    lowered = (text or "").lower()

    # Explicit calendar date: "20 November", "Nov 20", "20th Nov 2026".
    date_re = re.compile(
        r"\b(\d{1,2})(?:st|nd|rd|th)?\s+"
        r"(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)"
        r"(?:\s+(\d{4}))?\b", re.IGNORECASE)
    match = date_re.search(text or "")
    if match:
        day = int(match.group(1))
        month = _MONTHS[match.group(2).lower()]
        year = int(match.group(3)) if match.group(3) else ref.year
        try:
            due = date(year, month, day)
        except ValueError:
            due = None
        if due is not None:
            if due < ref:  # presumably next year
                try:
                    due = date(year + 1, month, day)
                except ValueError:
                    due = None
            if due is not None:
                return {"stated": True, "kind": "date",
                        "label": due.strftime("%d %B %Y"),
                        "due": due, "days": (due - ref).days}

    # "by Friday" / "by next Monday" — the next occurrence of that weekday.
    by_day = re.search(r"\bby\s+(next\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
                       lowered)
    if by_day:
        target = _WEEKDAYS[by_day.group(2)]
        delta = (target - ref.weekday()) % 7
        if delta == 0:
            delta = 7
        if by_day.group(1):
            delta += 7
        due = ref + timedelta(days=delta)
        return {"stated": True, "kind": "relative",
                "label": "by %s" % due.strftime("%A %d %B"),
                "due": due, "days": delta}

    # "in 2 weeks" / "within 3 days" / "in a month".
    in_re = re.search(
        r"\b(?:in|within)\s+(?:a|an|(\d+))\s+(day|days|week|weeks|month|months)\b", lowered)
    if in_re:
        count = int(in_re.group(1)) if in_re.group(1) else 1
        unit = in_re.group(2)
        days = count * (1 if "day" in unit else 7 if "week" in unit else 30)
        due = ref + timedelta(days=days)
        return {"stated": True, "kind": "relative",
                "label": "within %d day%s" % (days, "s" if days != 1 else ""),
                "due": due, "days": days}

    # "end of this month" / "end of November".
    end_re = re.search(r"\bend of\s+(?:this\s+)?(month|november|december|january|february|march|april|may|june|july|august|september|october)\b",
                       lowered)
    if end_re:
        word = end_re.group(1)
        if word == "month":
            month, year = ref.month, ref.year
        else:
            month, year = _MONTHS[word], ref.year
            if month < ref.month:
                year += 1
        if month == 12:
            due = date(year, 12, 31)
        else:
            due = date(year, month + 1, 1) - timedelta(days=1)
        return {"stated": True, "kind": "relative",
                "label": "end of %s" % due.strftime("%B"),
                "due": due, "days": (due - ref).days}

    if re.search(r"\b(asap|a\.s\.a\.p\.|urgent|urgently|right away|immediately|today|tomorrow)\b", lowered):
        return {"stated": True, "kind": "asap", "label": "ASAP / urgent",
                "due": None, "days": None}
    if re.search(r"\b(no rush|no hurry|whenever|no deadline|flexible|take your time)\b", lowered):
        return {"stated": True, "kind": "flexible", "label": "flexible / no rush",
                "due": None, "days": None}
    return {"stated": False, "kind": None, "label": None, "due": None, "days": None}


def extract_contact(text: str):
    """Extract sender name, email, phone and website from an inquiry."""
    raw = text or ""
    email = EMAIL_RE.search(raw)
    phone = PHONE_RE.search(raw)
    url = URL_RE.search(raw)

    name = None
    for pattern in _NAME_RES:
        match = pattern.search(raw)
        if match:
            candidate = match.group(1).strip()
            first = candidate.split()[0].lower()
            if first not in _NON_NAMES and candidate.lower() not in ("sir", "madam"):
                name = candidate
                break

    # A short first line that looks like a signature, e.g. "Thanks, Sarah".
    if name is None:
        signoff = re.search(r"(?:thanks|regards|cheers|best)[, ]+\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,1})\s*$",
                            raw.strip(), re.IGNORECASE | re.MULTILINE)
        if signoff:
            name = signoff.group(1).strip()

    return {
        "name": name,
        "email": email.group(0) if email else None,
        "phone": phone.group(0).strip() if phone else None,
        "website": url.group(0) if url else None,
    }


def extract_service(text: str):
    """Detect which service the lead is asking about, or None.

    Each service scores points from its matched keywords: multi-word
    phrases (e.g. "landing page") count 3, distinctive single words
    (e.g. "seo", "logo") count 2, and generic words ("website",
    "marketing") count only 1 — so "I need SEO for my website" scores
    SEO, not Website Development. Ties go to the service listed first.
    """
    raw = text or ""
    best_service = None
    best_score = 0
    for service, keywords in SERVICES.items():
        score = 0
        for keyword in keywords:
            if _whole_word(raw, keyword):
                if " " in keyword:
                    score += 3
                elif keyword in ("website", "marketing"):
                    score += 1
                else:
                    score += 2
        if score > best_score:
            best_score = score
            best_service = service
    return best_service


def extract_source(text: str):
    """Detect how the lead found the freelancer, or None."""
    raw = text or ""
    for pattern, kind in _SOURCE_PATTERNS:
        match = re.search(pattern, raw, re.IGNORECASE)
        if match:
            detail = match.group(1) if match.lastindex else None
            if kind == "referral":
                return {"kind": "referral", "detail": detail}
            if kind == "platform":
                return {"kind": "platform", "detail": (detail or "").strip().lower() or None}
            return {"kind": kind, "detail": detail}
    return None


def extract_facts(text: str, ref: date | None = None):
    """Run every extractor and return one facts dict for the inquiry."""
    raw = text or ""
    budget = extract_budget(raw)
    timeline = extract_timeline(raw, ref=ref)
    contact = extract_contact(raw)
    service = extract_service(raw)
    source = extract_source(raw)
    words = _word_count(raw)
    questions = len(re.findall(r"\?", raw))
    return {
        "text": raw,
        "words": words,
        "questions": questions,
        "budget": budget,
        "timeline": timeline,
        "contact": contact,
        "service": service,
        "source": source,
    }
