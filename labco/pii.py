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

# Keywords that introduce an identifier, by class. Longer alternatives first
# (alternation is leftmost-first: "cédula de extranjería" before "cédula").
_PHONE_KW = (r"tel(?:[ée]fonos?)?\.?|cel(?:ular(?:es)?)?\.?|m[óo]vil(?:es)?|pbx|fax|whats[ae]pp|contacto|"
             r"ll[aá]m(?:e|ar|enos) al|comun[ií](?:quese|carse) al")
_PERSON_KW = (
    r"n[uú]mero de identificaci[óo]n tributaria|c[ée]dula de extranjer[íi]a|c[ée]dula(?: de ciudadan[íi]a)?|"
    r"documento de identidad|doc\.? de identidad|tarjeta de identidad|tarjeta profesional|"
    r"identificaci[óo]n(?: tributaria)?|pasaporte|nuip|nit|rut|"
    r"c\.?\s?c\.?|c\.\s?e\.|t\.?\s?p\.?|t\.\s?i\."
)
_RECORD_KW = (r"cuenta(?: de ahorros| corriente| bancaria)?|matr[íi]cula(?: mercantil)?|radicado")
ID_KEYWORDS = f"{_PHONE_KW}|{_PERSON_KW}|{_RECORD_KW}"

# What may sit between the keyword and the number in Colombian practice:
# "NIT. 900…", "C.C. No. 00.000.311", "cédula de ciudadanía número …", "N.° …",
# "N.o", "Nro. …", ":", "#", "|" (table cells), "(" and up to two capitalised
# words such as a bank name ("cuenta Bancolombia 123…"). Every alternative
# consumes at least one non-space character and whitespace is matched once,
# after each token.
# Possessive quantifiers (*+, {0,2}+; Python >= 3.11) never give back what they
# matched: "No." could otherwise be read as a separator or as a capitalised
# word, and that ambiguity made "NIT No. No. No. …" quadratic.
ID_SEPARATORS = (r"(?:(?:[:#|]|n[o°º]\.?|n\.\s?[°ºo]\.?|n[uú]mero|n[uú]m\.|nro\.?|(?:de|del|en|el|la)\b)\s*)*+"
                 r"(?:(?-i:[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñ]+)\s+){0,2}+"
                 r"(?:(?:[:#|]|n[o°º]\.?|n[uú]mero)\s*)*+")
# The number: optional passport-style letter prefix, an opening "(", "+" or
# "(+57)", then digits with Colombian separators (dots, commas, apostrophes as
# millions separator, hyphens, en/em dashes, spaces, parentheses).
_NUMBER = r"(?-i:[A-Z]{1,3}-?)?[(+]{0,3}\d[\d.,'’\-–—\s()]{4,40}\d"
ID_PATTERN = re.compile(
    rf"(?i)\b(?P<kw>{ID_KEYWORDS})\.?\s*(?P<sep>{ID_SEPARATORS})(?P<num>{_NUMBER})"
)
# A keyword followed by a short description and then an explicit marker:
# "Teléfono fijo: …", "NIT de la sociedad: …", "Cédula del representante legal: …",
# "cuenta corriente Banco de Bogotá No. …". Up to five words of any case; the marker
# is required. Without it ("Teléfono fijo 601 …") the description is indistinguishable
# from prose such as "Identificación del riesgo 2026-123456", so that form is a known,
# documented gap rather than a source of false positives.
_MARK = r"(?::|#|n[o°º]\.?|n\.\s?[°ºo]\.?|n[uú]mero|nro\.?)"
DESCRIBED_PATTERN = re.compile(
    rf"(?i)\b(?P<kw>{ID_KEYWORDS})(?!\w)(?P<words>(?:[\s,]+(?!{_MARK}\s*[(+\d])[^\W\d_][\w.]*){{1,5}}?)"
    rf"\s*(?P<sep>{_MARK})\s*(?P<num>{_NUMBER})"
)
# Further numbers listed after the first one: "601 345 6789 / 315 …", "… y …", "…, …".
_MORE = re.compile(rf"(?i)\s*(?:/|,|;|\by\b|\bo\b)\s*(?P<num>{_NUMBER})")
# Inside one capture, these split it into separate numbers.
_SPLIT = re.compile(r"\s*/\s*|,\s+|;\s*|\s{2,}")
# Shapes that are identifiers with or without a keyword: a Colombian mobile
# number (3xx xxx xxxx, optionally +57) and a 23-digit judicial radicado.
# Keyword-free mobiles must look like phone numbers (separated 3-3-4 groups, or a
# +57 prefix): a bare 10-digit run is as likely an amount in pesos (3.456.789.123
# written without dots) and is left to the keyword rules. A trailing sentence
# period or comma is allowed; a decimal continuation is not.
_BARE_MOBILE = re.compile(
    r"(?<!\d)(?<!\d[.,])(?:(?:\(?\+?57\)?[\s.-]?)?\(?3\d{2}\)?[\s.-]\d{3}[\s.-]\d{4}|\+57[\s.-]?3\d{9})"
    r"(?!\d|[.,]\d)")
# Words after which a phone-shaped number is a document or money figure, not a phone.
_NOT_A_PHONE_BEFORE = re.compile(
    r"(?i)(?:factura|orden(?: de compra)?|pedido|referencia|ref\.|c[óo]digo|consecutivo|contrato|proceso|"
    r"expediente|acta|resoluci[óo]n|decreto|ley|valor|total|cop|\$|nit|cuenta|radicado)\W{0,6}$")
_BARE_RADICADO = re.compile(r"(?<![\d-])\d{5}-?\d{2}-?\d{2}-?\d{3}-?\d{4}-?\d{5}-?\d{2}(?![\d-])")
_YEAR_RANGE = re.compile(r"^(?:19|20)\d{2}\s*[-–—]\s*(?:19|20)\d{2}$")
# Money with cents ("1.234.567,89") and year-prefixed case numbers ("2024-123456") are
# not phone numbers or personal IDs.
_MONEY = re.compile(r"^\d{1,3}(?:\.\d{3})+,\d{1,2}$")
_YEAR_PREFIXED = re.compile(r"^(?:19|20)\d{2}-\d{3,}$")
# A NIT/RUT has 9 digits plus a check digit; shorter figures after "NIT" are something else.
_NIT_KW = re.compile(r"(?i)nit|rut|n[uú]mero de identificaci[óo]n tributaria")
_DATE = re.compile(r"^(?:\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{4}[-/.]\d{1,2}[-/.]\d{1,2})$")
# "cuenta" also names PUC accounting codes (1-8 digits: "Cuenta: 110505"); bank
# account numbers are longer.
_MIN_DIGITS = {"cuenta": 9, "cuenta_untyped": 10}
_EXPLICIT_SEP = re.compile(r"[:#|]|(?i:\bn[o°º.]|\bn[uú]m|\bnro)|[A-ZÁÉÍÓÚÑ]")
# Longest plausible single identifier per class (digits). Longer means two
# numbers run together, where a 0000 block in one can mask a real other one.
_MAX_DIGITS = {"phone": 12, "person": 11}

# The lookbehind starts a match only at the beginning of a token; without it a long
# run of local-part characters with no "@" was rescanned from every position.
EMAIL_PATTERN = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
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


def _kw_class(kw: str) -> str:
    k = kw.lower()
    if re.fullmatch(_PHONE_KW, k):
        return "phone"
    if re.fullmatch(_RECORD_KW, k):
        return "record"
    return "person"


def _check_number(raw: str, cls: str, kw: str, sep: str, words: str = "") -> list[str]:
    """Every offending number in `raw` (empty when all are fictitious)."""
    # A bare "cuenta" needs an explicit marker (":", "No.", a bank name):
    # "cuenta 2.345.678 de pesos" and "cuenta de 2.345.678" are amounts.
    is_cuenta = kw.lower().startswith("cuenta")
    if kw.lower() == "cuenta" and not (_EXPLICIT_SEP.search(sep) or words.strip()):
        return []
    # "Cuenta: 250505001" with no account type, bank or "No." is usually a PUC code.
    typed = kw.lower() != "cuenta" or bool(words.strip()) or bool(re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]", sep))
    min_digits = (_MIN_DIGITS["cuenta"] if typed else _MIN_DIGITS["cuenta_untyped"]) if is_cuenta else 6
    bad: list[str] = []
    for chunk in _SPLIT.split(raw.strip()):
        chunk = chunk.strip()
        if not chunk or _YEAR_RANGE.match(chunk) or _DATE.match(chunk) or _MONEY.match(chunk):
            continue
        if cls == "phone" and _YEAR_PREFIXED.match(chunk):
            continue
        digits = re.sub(r"\D", "", chunk)
        if len(digits) < (9 if _NIT_KW.fullmatch(kw.strip(". ")) else min_digits):
            continue
        if "0000" not in digits:
            bad.append(chunk)
        elif len(digits) > _MAX_DIGITS.get(cls, 99):
            bad.append(chunk)  # numbers run together: a 0000 block could be masking a real one
    return bad


def scan_text(text: str, denylist: list[str] | None = None) -> list[Finding]:
    findings: list[Finding] = []
    seen: set[tuple[int, str]] = set()
    for pat in (ID_PATTERN, DESCRIBED_PATTERN):
        for m in pat.finditer(text):
            cls = _kw_class(m.group("kw"))
            words = m.groupdict().get("words") or ""
            numbers = [(m.start("num"), m.group("num"))]
            pos = m.end()
            while (more := _MORE.match(text, pos, min(len(text), pos + 80))) is not None:
                numbers.append((more.start("num"), more.group("num")))
                pos = more.end()
            for at, raw in numbers:
                for bad in _check_number(raw, cls, m.group("kw"), m.group("sep") or "", words):
                    if (at, bad) not in seen:
                        seen.add((at, bad))
                        findings.append(Finding("identifier_not_fictitious", bad, _ctx(text, m.start())))
    flagged = {f.value for f in findings}
    for pat in (_BARE_MOBILE, _BARE_RADICADO):
        for m in pat.finditer(text):
            if pat is _BARE_MOBILE and _NOT_A_PHONE_BEFORE.search(text[max(0, m.start() - 40):m.start()]):
                continue
            if "0000" not in re.sub(r"\D", "", m.group(0)) and m.group(0) not in flagged:
                findings.append(Finding("identifier_not_fictitious", m.group(0), _ctx(text, m.start())))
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
