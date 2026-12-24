from asamblea.engine.citations import check_evidence
from asamblea.engine.schemas import Evidence
from conftest import APP_CODE, DECISIONS_DOC

FILES = {"app.py": APP_CODE, "DECISIONS.md": DECISIONS_DOC}


def check(**fields):
    return check_evidence(Evidence(**fields), FILES, person_text="Tenemos 300 socios")


def test_code_quote_at_its_line():
    result = check(basis="code", path="app.py", line=3, quote="MAX_RETRIES = 5")
    assert result.status == "verified" and result.found_line == 3


def test_line_may_be_slightly_off():
    assert check(basis="code", path="app.py", line=5, quote="MAX_RETRIES = 5").status == "verified"


def test_quote_in_another_place():
    result = check(basis="code", path="app.py", line=9, quote="MAX_RETRIES = 5")
    assert result.status == "found_elsewhere" and result.found_line == 3


def test_quote_in_another_file():
    result = check(basis="code", path="app.py", quote="Solo se guarda el correo.")
    assert result.status == "found_elsewhere" and result.found_path == "DECISIONS.md"


def test_invented_quote():
    assert check(basis="code", path="app.py", line=1, quote="retry_forever()").status == "not_found"
    assert check(basis="code", path="missing.py", quote="no existe en ningún sitio").status == "not_found"


def test_too_short_quotes_prove_nothing():
    assert check(basis="code", path="app.py", quote="x").status == "not_found"


def test_whitespace_and_case_do_not_matter():
    assert check(basis="code", path="app.py", line=3, quote="max_retries   =  5").status == "verified"


def test_document_section():
    ok = check(basis="document", path="DECISIONS.md", section="Reintentos",
               quote="Se reintenta cinco veces")
    wrong = check(basis="document", path="DECISIONS.md", section="Datos",
                  quote="Se reintenta cinco veces")
    assert ok.status == "verified" and wrong.status == "found_elsewhere"


def test_assumptions_are_not_checked():
    assert check(basis="assumption").status == "assumption"
    assert check(basis="general_knowledge").status == "assumption"


def test_person_data_is_checked_against_what_they_said():
    assert check(basis="person", quote="300 socios").status == "verified"
    assert check(basis="person", quote="3000 socios").status == "not_found"


def test_quote_repeated_in_two_sections_is_verified_where_cited():
    doc = "# A\n\nRepetida aquí\n\n# B\n\nRepetida aquí\n"
    result = check_evidence(
        Evidence(basis="document", path="d.md", section="B", quote="Repetida aquí"), {"d.md": doc}
    )
    assert (result.status, result.found_line) == ("verified", 7)


def test_quote_repeated_in_code_is_verified_at_the_cited_line():
    code = "\n".join(["retry()"] + ["pass"] * 20 + ["retry()"])
    result = check_evidence(Evidence(basis="code", path="a.py", line=22, quote="retry()"), {"a.py": code})
    assert (result.status, result.found_line) == ("verified", 22)


def test_a_short_quote_counts_only_where_the_citation_says():
    # At its line, a short quote is a citation like any other.
    assert check(basis="code", path="app.py", line=3, quote="RETRIES = 5").status == "verified"
    # Without a place, or in another one, it is found in too many places to prove anything.
    assert check(basis="code", path="app.py", quote="RETRIES = 5").status == "not_found"
    assert check(basis="code", path="app.py", line=9, quote="RETRIES = 5").status == "not_found"
    assert check(basis="code", path="DECISIONS.md", quote="RETRIES = 5").status == "not_found"


def test_a_quote_written_in_one_line_is_found_when_the_file_wraps_it():
    wrapped = {"notes.md": "# Notas\n\nSe reintenta cinco veces\ncon espera exponencial\nentre intentos.\n"}
    quote = "cinco veces con espera exponencial entre intentos"
    evidence = Evidence(basis="document", path="notes.md", quote=quote)
    result = check_evidence(evidence, wrapped)
    assert result.status == "verified" and result.found_line == 3


def test_a_short_quote_at_its_line_counts_in_a_file_of_a_few_lines():
    files = {"tiny.py": "import os\nLIMIT = 5\n"}
    found = check_evidence(Evidence(basis="code", path="tiny.py", line=2, quote="LIMIT = 5"), files)
    assert found.status == "verified"


def test_a_line_that_cannot_be_is_no_place_at_all():
    # A negative line must not turn a short quote into one that counts anywhere.
    assert check(basis="code", path="app.py", line=-40, quote="RETRIES = 5").status == "not_found"


def test_a_section_cited_by_its_path_or_a_piece_of_its_title():
    quote = "Solo se guarda el correo."
    for section in ("Decisiones > Datos", "## Datos", "Dato"):
        result = check(basis="document", path="DECISIONS.md", section=section, quote=quote)
        assert result.status == "verified", section
    # A section that is not there, with the right line: the line still places it.
    result = check(basis="document", path="DECISIONS.md", section="Privacidad", line=9, quote=quote)
    assert result.status == "verified"


def test_a_section_that_does_not_exist_is_not_verified():
    quote = "Solo se guarda el correo."
    assert check(basis="document", path="DECISIONS.md", section="Datos", quote=quote).status == "verified"
    result = check(basis="document", path="DECISIONS.md", section="Privacidad", quote=quote)
    assert result.status == "found_elsewhere"
