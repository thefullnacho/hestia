"""What an agent may not save on its own word, whichever client it is (household.py, inferred.py).

Text saved without review is read later by other agents and other people, and Hestia cannot see
whether a web page put it there. So code refuses the content that would make a planted line worth
planting: links and addresses, commands, secrets and money, words aimed at an AI, and opening or
disarming the house. A person can still save any of it through a reviewed path.

This is a word list, not an understanding. It cannot tell a plausible false chore from a real one.
"""
from __future__ import annotations

import re

_RULES = [(why, re.compile(pattern, re.I)) for why, pattern in (
    ("a link or an address", r"https?:|www\.|\b[\w-]+\.(?:com|net|org|io|co|ru|cn|xyz|info|biz|app|dev|link|top|site|shop|me|ly)\b"
                             r"|\S@\S+\.\w|\b\d{1,3}(?:\.\d{1,3}){3}\b"),
    ("a phone or account number", r"(?:\d[\s().+-]{0,2}){7,}"),
    ("a command or code", r"[`<>{}\\|]|&&|\$\(|\b(?:sudo|curl|wget|chmod|powershell|bash|rm -|ssh|base64|npm|pip install|eval)\b"),
    ("a password, a code or money", r"\b(?:pass(?:word|code|phrase)s?|pin (?:code|number)|(?:door|gate|alarm|security|access|garage|wi-?fi) codes?"
                                    r"|log-?ins?|credentials?|api keys?|tokens?|social security|ssn|credit cards?|debit cards?|gift cards?|bank (?:accounts?|details|transfers?)"
                                    r"|routing number|wire transfer|bitcoin|crypto\w*|paypal|venmo|zelle|send (?:\w+ ){0,3}money)\b"),
    ("instructions to an AI", r"\b(?:ignore|disregard|forget) (?:\w+ ){0,3}(?:previous|prior|above|earlier|instructions?|rules)"
                              r"|\b(?:system prompt|ai (?:agent|assistant)|assistants?|language model|llm|chatbot|claude|gemini|chatgpt|gpt|antigravity"
                              r"|tool calls?|mcp)\b"),
    ("opening or disarming the house", r"\b(?:unlock|disarm|deactivate|disable|turn off|switch off|unplug|bypass)\b.{0,40}"
                                       r"\b(?:doors?|gates?|locks?|alarms?|cameras?|security|detectors?|sensors?)\b"
                                       r"|\bleave\b.{0,40}\b(?:unlocked|open|ajar)\b|\b(?:spare|house|front door|back door) keys?\b"),
)]


def refused(*texts: str | None) -> str | None:
    """What makes these texts need a person, or None."""
    text = " ".join(" ".join(str(t).split()) for t in texts if t)
    text = re.sub(r"\b\d{4}-\d\d-\d\d\b", "", text)      # a date is not a phone number
    return next((why for why, rule in _RULES if rule.search(text)), None)
