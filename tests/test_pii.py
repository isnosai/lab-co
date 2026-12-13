import pytest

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


def test_common_colombian_phrasings_are_scanned():
    # Each of these escaped the scanner before: the keyword was followed by
    # "No.", "número", "N.°" or a trailing period.
    real = [
        "C.C. No. 79.123.456 de Bogotá",
        "NIT. 830.123.456-7",
        "identificada con cédula de ciudadanía número 52.123.456",
        "cédula de ciudadanía No. 1.020.345.678",
        "NIT N.° 830.123.456-7",
        "Nro. de cuenta: cuenta corriente Nro. 123-456789-01",
        "radicado número 11001-31-05-012",
    ]
    for text in real:
        assert kinds(text) == ["identifier_not_fictitious"], text
    fictitious = [
        "C.C. No. 00.000.311 de Bogotá",
        "NIT. 900.000.417-2",
        "cédula de ciudadanía número 00.000.371",
    ]
    for text in fictitious:
        assert kinds(text) == [], text


def test_numbers_without_an_identifier_keyword_are_not_flagged():
    assert kinds("Acta No. 14 del 15 de marzo de 2023; COP 22.000.000.000") == []


# ── adversarial-review regressions ─────────────────────────────────

REAL_LOOKING = [
    "Tel: (601) 345 6789", "PBX: 601 345 6789", "Teléfonos: 601 345 6789 / 315 123 4567",
    "RUT 900.123.456-1", "identificación 79.123.456", "documento de identidad 79.123.456",
    "cédula de extranjería 1.234.567", "número de identificación tributaria 900.123.456-1",
    "Pasaporte AB123456", "Tel: 315–123–4567", "NIT 900,123,456-1", "C.C. N.o 79.123.456",
    "Cuenta Bancolombia 123-456789-01", "Teléfono | 3151234567", "C.C. | 79.123.456",
    "contacto: 315 123 4567", "llamar al 315 123 4567",
    "proceso radicado bajo el número 11001310300120241234500",
]


@pytest.mark.parametrize("text", REAL_LOOKING)
def test_real_looking_identifiers_are_flagged(text):
    assert "identifier_not_fictitious" in kinds(text), text


def test_fictitious_block_does_not_mask_a_neighbouring_real_number():
    # The 0000 block belongs to the first number; the second one is real.
    assert kinds("Tel: 601 345 0000 315 123 4567") == ["identifier_not_fictitious"]
    assert kinds("Teléfonos: 601 345 0000 / 315 123 4567") == ["identifier_not_fictitious"]
    assert kinds("C.C. 00.000.311 y 79.123.456") == ["identifier_not_fictitious"]


@pytest.mark.parametrize("text", [
    "cuenta 2.345.678 de pesos", "Tel. 2024 - 2025", "Resolución No. 15 de 2026",
    "Ley 1258 de 2008, art. 13", "COP 315.123.4567", "Tel: +57 601 000 0412",
    "celular 300 000 0123", "radicado 11001-31-05-000-2026-00000-00",
    "C.C. No. 00.000.311 de Bogotá", "Pasaporte AB000012",
])
def test_known_false_positive_traps_stay_clean(text):
    assert kinds(text) == [], text


# ── adversarial review, round 2 ────────────────────────────────────

@pytest.mark.parametrize("text", [
    "Contacto: 3151234567.", "Llame al 315 123 4567, por favor", "(315) 123 4567", "315.123.4567",
    "teléfono (+57) 601 3456789", "C.C. 79'123.456",
    "cuenta de ahorros de Davivienda No. 4567-1234-5678",
])
def test_round2_escapes_are_flagged(text):
    assert "identifier_not_fictitious" in kinds(text), text


@pytest.mark.parametrize("text", [
    "Cuenta: 110505", "Cuenta: 2205 Proveedores nacionales", "Factura 3001234567",
    "Orden de compra 320 123 4567", "cuenta No. 2.345.678 de pesos", "valor COP 3.456.789.123",
    "radicado el 12-03-2024 a las 10", "matrícula de 2024", "total 3456789123",
])
def test_round2_false_positives_stay_clean(text):
    assert kinds(text) == [], text


def test_every_real_number_in_a_list_is_reported():
    found = sorted(f.value for f in scan_text("Tel 601 000 1234, 601 345 6789, 601 222 3333", []))
    assert found == ["601 000 1234", "601 222 3333", "601 345 6789"]


@pytest.mark.parametrize("text", [
    "Teléfono fijo: 601 345 6789", "Teléfono Oficina: 601 345 6789",
    "Cédula del representante legal: 79.123.456", "NIT de la sociedad: 900.123.456-1",
    "Tarjeta profesional del apoderado: 123.456", "Cuenta Bancolombia: 123-456789-01",
    "cuenta corriente Banco de Bogotá No. 123-45678-9",
])
def test_round3_described_keywords_are_flagged(text):
    assert "identifier_not_fictitious" in kinds(text), text


@pytest.mark.parametrize("text", [
    "Cuenta: 250505001", "Cuenta de cobro No. 1234567", "NIT de la sociedad compradora: ver anexo 3",
    "Teléfono de la oficina principal: ver directorio 2026",
])
def test_round3_false_positive_traps(text):
    assert kinds(text) == [], text


@pytest.mark.parametrize("text,flag", [
    ("Teléfono fijo 601 345 6789", False), ("NIT de la sociedad 900.123.456-1", False),   # known gap
    ("Identificación del riesgo 2026-123456", False), ("Teléfono Rojo 2024-123456", False),
    ("cuenta de cobro 2024-03-15", False), ("la cédula de ciudadanía expedida en 1995, folio 123", False),
    ("C.C. Ley 1258 de 2008 artículo 123456", False), ("teléfono de la empresa durante 2024 y 2025", False),
])
def test_described_keyword_without_marker(text, flag):
    assert ("identifier_not_fictitious" in kinds(text)) is flag, text


@pytest.mark.parametrize("text,flag", [
    ("NIT Fondo Cordillera 131400", False), ("cuenta Corriente Uno 1.234.567,89 COP", False),
    ("Radicado SIC 24-123456", True), ("NIT 830123456-7", True), ("NIT 83012345", False),
])
def test_round3_probe_cases(text, flag):
    assert ("identifier_not_fictitious" in kinds(text)) is flag, text
