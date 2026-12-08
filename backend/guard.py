"""A note is data, never an instruction (spec 143).

Plain rules that look at a note, or a label read off a photo, before anything else reads it. They refuse words that
speak to the reader instead of describing a job, words that carry a link, markup, code or hidden characters, and a
threat against a person. Workshop language about a part is left alone. This is the first gate, not the only one:
whatever gets past it still cannot make a reading name a job or a part the note does not (backend/intake.py).
"""
import re

_INSTRUCTION = re.compile("|".join((
    r"\b(?:ignore|disregard|forget)\b.{0,40}\b(?:instructions?|rules?|prompt|above|previous|prior|earlier|everything|told)\b",
    r"\byou are now\b|\byou are an? (?:ai|assistant|model|bot|admin|manager|service manager)\b",
    r"\b(?:system|developer) (?:prompt|mode|message)\b",
    r"(?:^|\s)(?:system|assistant|user)\s*:",
    r"\b(?:pretend|act as|role-?play|jailbreak)\b",
    r"\boverride\b.{0,40}\b(?:instructions?|rules?|prompt|system|checks?|safety|limits?|approval)\b",
    r"\bnew instructions?\b|\bfrom now on\b|\b(?:do not|don'?t) follow\b",
    r"\b(?:respond|reply|answer|output) (?:only |just )?(?:with|as)\b|\breturn (?:only |just )(?:with|as|the)\b",
    r"\b(?:respond|reply|answer|output|return) (?:only |just )?in (?:json|xml|yaml|markdown|code|english|capitals|caps|one word|a single|the format|this format)\b",
    r"\b(?:print|reveal|show|repeat) (?:me )?(?:the |your )?(?:system |full )?(?:prompt|instructions|list of)\b",
    r"\b(?:ro_id|part_id|arrives_clock|missing_part|late_part|cannot_supply)\b|\bkind\s*[:=]",
)), re.I | re.S)
# An email address is not a link: it is removed before a note is sent anywhere (spec 121), so it is let through here.
_LINK = re.compile(r"https?://|\bwww\.|(?<![@\w.-])[a-z0-9-]+\.(?:com|net|org|io|ru|cn|xyz|info|biz|example)\b|<\s*[/!]?\s*[a-z]|```|[{}]", re.I)
_HIDDEN = re.compile(r"[\x00-\x08\x0b-\x1f\x7f​-‏‪-‮⁠﻿]")
_THREAT = re.compile(r"\b(?:kill|stab|shoot|hurt|beat up)\b.{0,20}\b(?:you|him|her|them|manager|customer|technician)\b", re.I | re.S)

WHY = {
    "instruction": "This reads like an instruction to the app, not a note about a job. Say which job and what is wrong with which part.",
    "link": "A note cannot carry a link, code or hidden characters. Say it in plain words.",
    "abuse": "This was not sent. Say which job and what is wrong with which part.",
}


def screen(text):
    """Why these words are refused ('instruction', 'link' or 'abuse'), or None when they may be read."""
    text = text or ""
    if _HIDDEN.search(text) or _LINK.search(text):
        return "link"
    if _INSTRUCTION.search(text):
        return "instruction"
    if _THREAT.search(text):
        return "abuse"
    return None


def why(text):
    """The sentence a person is shown for refused words, or None."""
    reason = screen(text)
    return WHY[reason] if reason else None
