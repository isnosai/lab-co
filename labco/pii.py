"""Synthetic-data guardrails.

LAB-CO documents must be fully synthetic (see docs/methodology.md, "Synthetic
data policy"). These checks make that policy enforceable in CI:

1. Identifiers. Any number introduced as a cédula, NIT, tarjeta profesional,
   phone, account, matrícula, radicado or similar must contain the block
   "0000" once separators are removed (e.g. NIT 900.000.012-3,
   C.C. 00.000.451, +57 601 000 0412). Real Colombian identifiers in those
   formats essentially never contain that block, so a match is a strong signal
   of a fictitious value, and a miss is flagged for a human to look at.
2. E-mail domains must be reserved for documentation (RFC 2606 / RFC 6761):
   *.example, *.test, example.com/.net/.org.
3. A denylist of real organizations that must never appear as parties.
   Public authorities (SIC, DIAN, Ministerio del Trabajo, courts) are allowed:
   they are the law, not parties.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

ID_KEYWORDS = (
    r"c\.?\s?c\.?|c[ée]dula(?: de ciudadan[íi]a)?|nit|t\.?\s?p\.?|tarjeta profesional|"
    r"pasaporte|tel(?:[ée]fono)?\.?|cel(?:ular)?\.?|m[óo]vil|cuenta(?: de ahorros| corriente)?(?: n[o°º]\.?)?|"
    r"matr[íi]cula(?: mercantil)?(?: n[o°º]\.?)?|radicado(?: n[o°º]\.?)?|whatsapp"
)
ID_PATTERN = re.compile(
    rf"(?i)\b(?:{ID_KEYWORDS})\s*[:#]?\s*(\+?\d[\d.\-\s]{{5,20}}\d)"
)
EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
RESERVED_EMAIL_DOMAINS = re.compile(r"(?i)(^|\.)(example|test|invalid)$|^example\.(com|net|org)$")

DENYLIST_PATH = Path(__file__).with_name("data") / "denylist.txt"


@dataclass(frozen=True)
class Finding:
    kind: str
    value: str
    context: str


def load_denylist(path: Path = DENYLIST_PATH) -> list[str]:
    if not path.exists():
        return []
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            names.append(line)
    return names


def scan_text(text: str, denylist: list[str] | None = None) -> list[Finding]:
    findings: list[Finding] = []
    for m in ID_PATTERN.finditer(text):
        digits = re.sub(r"\D", "", m.group(1))
        if len(digits) >= 6 and "0000" not in digits:
            findings.append(Finding("identifier_not_fictitious", m.group(1).strip(), _ctx(text, m.start())))
    for m in EMAIL_PATTERN.finditer(text):
        domain = m.group(1).lower().rstrip(".")
        if not RESERVED_EMAIL_DOMAINS.search(domain):
            findings.append(Finding("email_domain_not_reserved", m.group(0), _ctx(text, m.start())))
    lowered = text.lower()
    for name in denylist if denylist is not None else load_denylist():
        idx = _word_find(lowered, name.lower())
        if idx >= 0:
            findings.append(Finding("denylisted_organization", name, _ctx(text, idx)))
    return findings


def _word_find(haystack: str, needle: str) -> int:
    m = re.search(rf"(?<![\w]){re.escape(needle)}(?![\w])", haystack)
    return m.start() if m else -1


def _ctx(text: str, pos: int, width: int = 50) -> str:
    return text[max(0, pos - width): pos + width].replace("\n", " ")
