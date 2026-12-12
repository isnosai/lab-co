from labco.pii import scan_text


def kinds(text, denylist=None):
    return sorted({f.kind for f in scan_text(text, denylist or [])})


def test_fictitious_identifiers_pass():
    ok = "C.C. 00.000.311 — NIT 900.000.417-2 — Tel. +57 601 000 0412 — cuenta de ahorros No. 000-0000-12"
    assert kinds(ok) == []


def test_real_looking_identifiers_fail():
    assert kinds("identificada con C.C. 52.784.913 de Bogotá") == ["identifier_not_fictitious"]
    assert kinds("NIT 860.034.594-1") == ["identifier_not_fictitious"]
    assert kinds("celular 315 482 7719") == ["identifier_not_fictitious"]


def test_email_domains():
    assert kinds("escribir a mduarte@duartevelez.example") == []
    assert kinds("o a legal@example.com") == []
    assert kinds("o a juan@empresa.com.co") == ["email_domain_not_reserved"]


def test_denylist_word_boundaries():
    assert kinds("crédito con Bancolombia S.A.", ["Bancolombia"]) == ["denylisted_organization"]
    assert kinds("Banco del Páramo S.A.", ["Bancolombia"]) == []
