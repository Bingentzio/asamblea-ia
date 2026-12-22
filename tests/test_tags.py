from asamblea.engine.tags import ensure_tag, list_tags, load_fixed_tags, slugify


def test_slugify():
    assert slugify("Diseño de juegos") == "diseno_de_juegos"
    assert slugify("  QA / Pruebas ") == "qa_pruebas"


def test_fixed_tags_are_loaded(db):
    fixed = {t.slug for t in list_tags(db) if t.is_fixed}
    assert fixed == {t.slug for t in load_fixed_tags()}


def test_ensure_tag_reuses_fixed_tag_by_slug_or_label(db):
    assert ensure_tag(db, "security") == "security"
    assert ensure_tag(db, "seguridad") == "security"


def test_ensure_tag_creates_tag_on_the_fly(db):
    slug = ensure_tag(db, "Facturación")
    assert slug == "facturacion"
    tag = next(t for t in list_tags(db) if t.slug == slug)
    assert not tag.is_fixed and tag.label == "Facturación"


def test_ensure_tag_matches_labels_with_accents_in_any_case(db):
    assert ensure_tag(db, "ALMACÉN") == "warehouse"
    assert ensure_tag(db, "diseño de juegos") == "game_design"
