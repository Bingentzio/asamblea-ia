"""The page, as a person uses it: convene, follow the debate, take the floor, approve."""

import re

from playwright.sync_api import expect

WRITE = {"X-Asamblea": "1"}


def convene_from_the_form(page, question="¿Está bien el envío de recordatorios?"):
    page.get_by_placeholder("Por ejemplo").fill(question)
    page.get_by_role("button", name="Convocar la asamblea").click()
    expect(page).to_have_url(re.compile(r"#/revision/\d+$"))


def convene_by_api(page, server, **overrides):
    body = {
        "project_id": 1,
        "question": "¿Mantenemos los reintentos?",
        "review_type": "code_review",
        "agenda": [{"title": "Reintentos"}],
        "speaker_ids": ["senior-developer", "security", "qa"],
        "connection_id": 1,
        "rounds": 1,
        "pause_between_rounds": False,
        "deep_reading": False,
        **overrides,
    }
    response = page.request.post(f"{server.url}/api/reviews", data=body, headers=WRITE)
    assert response.ok, response.text()
    return response.json()["id"]


def wait_until_stopped(page, server, review_id):
    """Until the review stops running; returns its view."""
    for _ in range(200):
        view = page.request.get(f"{server.url}/api/reviews/{review_id}").json()
        if not view["is_running"]:
            return view
        page.wait_for_timeout(50)
    raise AssertionError("The review never stopped")


def test_first_screen_is_the_sample_project(app_page):
    expect(app_page).to_have_url(re.compile(r"#/proyecto/1$"))
    expect(app_page.get_by_role("heading", name="¿Qué llevas a la asamblea?")).to_be_visible()
    expect(app_page.get_by_text("notifications.py", exact=True)).to_be_visible()
    expect(app_page.get_by_text("Solo se leen. Tus ficheros no se tocan.")).to_be_visible()
    # A deep reading comes first: one call, and the rest only if it goes to the assembly.
    estimate = re.compile(
        r"1 llamada para la lectura \(unos .+ tokens\); unas 12 en total si después va a la asamblea"
    )
    expect(app_page.get_by_text(estimate)).to_be_visible()
    expect(app_page.get_by_text("Primero se hace una lectura a fondo, que es una llamada.")).to_be_visible()


def test_a_participant_shows_their_card(app_page):
    edurne = app_page.locator(".people .participant", has_text="Edurne")
    expect(edurne).to_contain_text("Analista de seguridad")
    card = app_page.locator("#participant-card")
    # In sight first: scrolling closes the card, and a person only points at what they see.
    edurne.scroll_into_view_if_needed()
    height = app_page.evaluate("document.documentElement.scrollHeight")
    edurne.hover()
    expect(card).to_be_visible()
    expect(card).to_contain_text("Le preocupa:")
    # It floats: the page does not grow, and the card stays inside the window.
    assert app_page.evaluate("document.documentElement.scrollHeight") == height
    box = card.bounding_box()
    assert box["y"] >= 0 and box["y"] + box["height"] <= app_page.viewport_size["height"]
    app_page.mouse.move(0, 0)
    expect(card).to_be_hidden()
    # A tap (focus) opens it too, for touch screens and the keyboard.
    edurne.focus()
    expect(card).to_be_visible()


def test_faces_are_drawn_from_the_seed(app_page):
    faces = app_page.locator(".people .avatar")
    expect(faces.first.locator("svg")).to_be_visible()
    # The same seed gives the same face; different profiles get different ones.
    drawn = app_page.evaluate(
        """async () => {
          const { faceSvg } = await import('/static/js/faces.js');
          const once = faceSvg('senior-developer', 'rebut').outerHTML;
          return [once === faceSvg('senior-developer', 'rebut').outerHTML,
                  once === faceSvg('security', 'rebut').outerHTML,
                  once === faceSvg('senior-developer', 'support').outerHTML];
        }"""
    )
    assert drawn == [True, False, False]


def test_a_whole_review_from_the_page(app_page):
    page = app_page
    convene_from_the_form(page)

    # First the deep reading, one call; then the person decides whether the assembly meets.
    expect(page.get_by_role("heading", name="La lectura a fondo está hecha. Tú decides.")).to_be_visible()
    expect(page.locator(".card.reading")).to_contain_text("Orden de trabajo")
    expect(page.locator(".finding .badge.alone").first).to_have_text("Nadie lo ha comprobado")
    page.get_by_role("button", name=re.compile("Llevar a la asamblea")).click()

    # The form pauses between rounds by default: the person gets the floor.
    expect(page.get_by_text("Ronda 1 terminada. Tienes la palabra.")).to_be_visible()
    # A pending amendment shows in place: the old text struck through, the new one beside it.
    amendment = page.locator(".proposal-card .amendment-inline").first
    expect(amendment.locator("del")).to_be_visible()
    expect(amendment.locator("ins.pending")).to_be_visible()
    # The assembly waits for the person: their seat lights up and they are at the lectern.
    expect(page.locator(".seat.you.turn")).to_be_visible()
    expect(page.locator(".lectern.your-turn")).to_contain_text("Tienes la palabra")
    # Statements are folded by round: round 1 so far, and no initial reports.
    expect(page.locator("details.round")).to_have_count(1)
    page.get_by_label("Añade un dato o corrige algo antes de seguir").fill("Somos 300 socios.")
    page.get_by_role("button", name="Pedir la palabra").click()
    expect(page.get_by_text("Somos 300 socios.")).to_be_visible()
    page.get_by_role("button", name="Seguir con la ronda 2").click()

    # Once they have voted: a hand up in every seat and the result in the middle.
    expect(page.locator(".lectern.results")).to_contain_text("Resultado de la votación")
    expect(page.locator(".raised-hand")).to_have_count(page.locator(".hall .seat:not(.you)").count())
    page.get_by_role("link", name="Ver el acta").click()
    # The result first; the full text, folded, one click away.
    expect(page.get_by_text("El acta completa")).to_be_visible()
    expect(page.get_by_role("heading", name="Acuerdos", exact=True)).to_be_visible()

    page.get_by_role("button", name="A favor").click()
    expect(page.get_by_role("button", name="A favor")).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".vote-bar", has_text="Tú")).to_contain_text("1 a favor")

    page.get_by_role("button", name="Aceptada").click()
    page.get_by_label("Por qué").last.fill("Me convence")
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Aprobar el acta").click()
    expect(page.get_by_text("Acta aprobada. Ya no se puede cambiar.")).to_be_visible()
    # Approved minutes take the next number of the project's minutes book, and the stamp falls.
    expect(page.get_by_text("Acta n.º 1", exact=True)).to_be_visible()
    expect(page.locator(".stamp.approved")).to_have_text("Aprobada")
    page.get_by_text("El acta completa").click()
    expect(page.get_by_text("Me convence").first).to_be_visible()


def test_the_reading_can_be_kept_without_the_assembly(app_page):
    page = app_page
    convene_from_the_form(page)
    page.get_by_role("button", name="Quedarme con la lectura").click()
    page.get_by_role("link", name="Ver el acta").click()
    expect(page.locator(".section-reading .notice")).to_contain_text("No se llevó a la asamblea")
    # Nobody voted: there is no ballot of speakers, and nothing the debate added.
    expect(page.get_by_role("heading", name="Votación", exact=True)).to_have_count(0)
    expect(page.get_by_role("heading", name="Qué aportó el debate")).to_have_count(0)


def test_the_form_can_still_convene_with_initial_reports(app_page):
    page = app_page
    # How it starts is in sight, not folded with the advanced options.
    expect(page.get_by_text("Todos los ponentes parten de esa lectura")).to_be_visible()
    page.get_by_label("Empezar con una lectura a fondo").uncheck()
    expect(page.get_by_text("cada ponente hace primero su informe sin ver a nadie")).to_be_visible()
    expect(page.get_by_text(re.compile(r"Unas 17 llamadas \(unos \d+ mil tokens\)"))).to_be_visible()
    convene_from_the_form(page)
    expect(page.get_by_text("Ronda 1 terminada. Tienes la palabra.")).to_be_visible()
    expect(page.locator("details.round")).to_have_count(2)


def test_model_and_person_text_is_never_html(app_page, server):
    review_id = convene_by_api(app_page, server, question="<img src=x onerror=alert(1)> ¿Vale?")
    app_page.goto(f"{server.url}/#/revision/{review_id}")
    expect(app_page.get_by_role("heading", name="<img src=x onerror=alert(1)> ¿Vale?")).to_be_visible()
    assert app_page.locator("main img").count() == 0


def test_correcting_the_draft_survives_other_actions(app_page, server):
    review_id = convene_by_api(app_page, server)
    wait_until_stopped(app_page, server, review_id)
    app_page.goto(f"{server.url}/#/revision/{review_id}/acta")
    app_page.get_by_text("El acta completa").click()
    app_page.get_by_role("button", name="Corregir el borrador").click()
    draft = app_page.locator("textarea.mono")
    draft.fill("# Mi corrección")
    app_page.get_by_role("button", name="En contra").click()  # Redraws the screen.
    expect(draft).to_have_value("# Mi corrección")
    # Approving now would fix the old text for good and lose the correction.
    approve = app_page.get_by_role("button", name="Aprobar el acta")
    expect(approve).to_be_disabled()
    app_page.get_by_role("button", name="Guardar", exact=True).click()
    expect(approve).to_be_enabled()
    # Corrected by hand, the full text is the valid version and is shown open.
    expect(app_page.get_by_role("heading", name="Mi corrección")).to_be_visible()


def test_the_full_minutes_show_the_findings_as_a_table(app_page, server):
    review_id = convene_by_api(app_page, server)
    wait_until_stopped(app_page, server, review_id)
    app_page.goto(f"{server.url}/#/revision/{review_id}/acta")
    app_page.get_by_text("El acta completa").click()
    table = app_page.locator(".markdown table")
    expect(table.locator("th").first).to_have_text("N.º")
    expect(table.locator("tbody tr").first).to_be_visible()
    # What it takes to decide comes first; the detail, in the annex.
    expect(app_page.get_by_role("heading", name="Anexo: en qué se apoya")).to_be_visible()


def test_options_stay_open_while_changing_them(app_page):
    app_page.get_by_text("Opciones: 2 rondas").click()
    app_page.locator("details.options select").select_option("3")
    expect(app_page.locator("details.options select")).to_be_visible()
    expect(app_page.get_by_text("Opciones: 3 rondas")).to_be_visible()


def test_blank_agenda_items_fall_back_to_the_question(app_page):
    app_page.get_by_role("button", name="+ Añadir punto").click()
    convene_from_the_form(app_page, "¿Seguimos así?")
    expect(app_page.get_by_text("1. ¿Seguimos así?")).to_be_visible()


def test_a_late_answer_never_redraws_a_screen_already_left(app_page, server):
    review_id = convene_by_api(app_page, server)

    def slow(route):
        app_page.wait_for_timeout(1500)
        route.continue_()

    app_page.route("**/api/reviews/preview", slow)
    app_page.get_by_role("button", name="Valorar una idea").click()  # Asks for a new estimate.
    app_page.evaluate(f"location.hash = '#/revision/{review_id}'")
    heading = app_page.get_by_role("heading", name="¿Mantenemos los reintentos?")
    expect(heading).to_be_visible()
    app_page.wait_for_timeout(2000)  # The estimate arrives now.
    expect(heading).to_be_visible()


def test_a_stuck_review_can_be_resumed(app_page, server):
    review_id = convene_by_api(app_page, server, max_calls=2)
    wait_until_stopped(app_page, server, review_id)
    conn = server.db()
    # As if the runner had died without saying so.
    conn.execute(
        "UPDATE review SET status = 'running', stop_reason = NULL, max_calls = NULL WHERE id = ?",
        (review_id,),
    )
    conn.close()
    app_page.goto(f"{server.url}/#/revision/{review_id}")
    expect(app_page.get_by_text("La asamblea no está en marcha.")).to_be_visible()
    app_page.get_by_role("button", name="Reanudar").click()
    expect(app_page.get_by_role("link", name="Ver el acta")).to_be_visible()


def test_new_project_from_the_menu(app_page, tmp_path):
    folder = tmp_path / "code"
    folder.mkdir()
    (folder / "main.py").write_text("print('hola')\n", encoding="utf-8")
    app_page.get_by_role("button", name="+ Nuevo proyecto").click()
    dialog = app_page.get_by_role("dialog")
    dialog.get_by_label("Nombre").fill("Mi app")
    dialog.get_by_label("Carpetas que se leen, una por línea").fill(str(folder))
    dialog.get_by_role("button", name="Guardar", exact=True).click()
    expect(app_page.get_by_role("link", name="Mi app")).to_be_visible()
    expect(app_page.get_by_text("main.py")).to_be_visible()


def test_narrow_screen(app_page, server):
    five = ["senior-developer", "security", "qa", "support", "devils-advocate"]
    review_id = convene_by_api(app_page, server, speaker_ids=five)
    app_page.set_viewport_size({"width": 390, "height": 844})
    app_page.goto(f"{server.url}/#/revision/{review_id}")
    expect(app_page.get_by_role("link", name="Ver el acta")).to_be_visible()
    width = app_page.evaluate("document.documentElement.scrollWidth")
    assert width <= 390, "Nothing should overflow sideways on a phone"
    # The hall grows with its seats: nothing of it covers the statements below.
    rounds = app_page.locator("details.round")
    rounds.first.locator("summary").click(timeout=3000)
    expect(rounds.first).to_have_attribute("open", "")


def test_the_speaker_picker_keeps_its_size(app_page):
    app_page.get_by_role("button", name="Cambiar").first.click()
    dialog = app_page.locator("dialog[open]")
    expect(dialog).to_be_visible()
    # The limit warning only shows after trying to go past the limit.
    expect(dialog.get_by_text("Como mucho, 8 ponentes.")).to_be_hidden()

    def size(locator):
        box = locator.bounding_box()
        return round(box["width"]), round(box["height"])

    window_sizes, card_sizes = set(), set()
    chips = dialog.locator(".chips button")
    for i in range(chips.count()):
        chips.nth(i).click()
        expect(chips.nth(i)).to_have_attribute("aria-pressed", "true")
        window_sizes.add(size(dialog))
        card_sizes.update(size(card) for card in dialog.locator(".catalogue-card").all())
    assert len(window_sizes) == 1, window_sizes
    assert len(card_sizes) == 1, card_sizes


def test_connections_from_the_menu_to_the_convene_form(app_page, fake_claude):
    page = app_page
    page.get_by_role("link", name="Conexiones").click()
    expect(page).to_have_url(re.compile(r"#/conexiones$"))
    page.get_by_placeholder("Por ejemplo, Claude personal").fill("Claude personal")
    page.get_by_label("Modelo").select_option(label="Haiku")
    page.get_by_role("button", name="Añadir conexión").click()

    card = page.locator(".connection", has_text="Claude personal")
    expect(card.get_by_text("Cuenta: ane@example.org · Personal")).to_be_visible()
    expect(card.locator(".command code")).to_have_text("claude auth login")
    card.get_by_role("button", name="Probar").click()
    expect(card.get_by_text("Responde. Modelo: claude-test-1.")).to_be_visible()

    # Before convening, the account that will be used is in sight, and there is a cap.
    page.get_by_role("link", name="Asambleas", exact=True).click()
    page.locator(".connection-picker select").select_option(label="Claude personal (Claude Code)")
    expect(page.get_by_text("Cuenta: ane@example.org · Personal")).to_be_visible()
    expect(page.locator(".options summary")).to_contain_text("tope de 15 llamadas")

    page.get_by_role("link", name="Conexiones").click()
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator(".connection", has_text="Claude personal").get_by_role("button", name="Quitar").click()
    expect(page.locator(".connection")).to_have_count(1)


def test_a_long_proposal_is_trimmed_until_asked(app_page, server):
    review_id = convene_by_api(app_page, server)
    wait_until_stopped(app_page, server, review_id)
    long_text = "Reintentar solo los errores transitorios y registrar los fallidos. " * 12
    with server.db() as conn:
        conn.execute("UPDATE proposal_version SET text = ?", (long_text,))
    app_page.goto(f"{server.url}/#/revision/{review_id}")
    card = app_page.locator(".proposal-card")
    expect(card).to_have_class(re.compile(r"\btrimmed\b"))
    card.get_by_role("button", name="Leer la propuesta entera").click()
    expect(card).not_to_have_class(re.compile(r"\btrimmed\b"))
    expect(card.get_by_role("button", name="Leer menos")).to_be_visible()


def test_choosing_files_in_a_folder_that_does_not_fit(app_page, server, tmp_path):
    """A large repository: nothing ticked at first; folders, search, Todo and Nada."""
    page = app_page
    repo = tmp_path / "repo"
    (repo / "app" / "api").mkdir(parents=True)
    (repo / "app" / "web").mkdir(parents=True)
    (repo / "docs").mkdir()
    for path in ("app/api/orders.py", "app/api/users.py", "app/web/views.py", "docs/guide.md"):
        (repo / path).write_text(f"# {path}\n" + "x = 1\n" * 8_000, encoding="utf-8")  # 48 KB each
    created = page.request.post(
        f"{server.url}/api/workspaces/1/projects",
        data={"name": "Grande", "folders": [str(repo)]},
        headers=WRITE,
    ).json()
    page.goto(f"{server.url}/#/proyecto/{created['id']}")

    expect(page.get_by_text(re.compile(r"Las carpetas tienen 4 ficheros"))).to_be_visible()
    expect(page.get_by_text("0 de 4 ficheros")).to_be_visible()

    # A folder ticks what it holds; the folder above it is then half ticked.
    # (With so few files every folder starts open.)
    page.get_by_label("Toda la carpeta app/api").check()
    expect(page.get_by_text("2 de 4 ficheros")).to_be_visible()
    assert page.get_by_label("Toda la carpeta app", exact=True).evaluate("box => box.indeterminate")

    # The search finds files anywhere and keeps the box focused while typing.
    search = page.get_by_placeholder("Buscar un fichero")
    search.fill("gui")
    page.keyboard.type("de")
    expect(search).to_have_value("guide")
    expect(search).to_be_focused()
    page.get_by_role("button", name="Marcarlos", exact=True).click()
    expect(page.get_by_text("3 de 4 ficheros")).to_be_visible()
    expect(page.get_by_text(re.compile(r"No caben y no se envían 1"))).to_be_visible()

    search.fill("")
    page.get_by_role("button", name="Todo", exact=True).click()
    expect(page.get_by_text("4 de 4 ficheros")).to_be_visible()
    page.get_by_role("button", name="Nada", exact=True).click()
    expect(page.get_by_text("0 de 4 ficheros")).to_be_visible()

    # Only what is ticked is sent.
    page.get_by_label("Toda la carpeta docs").check()
    page.get_by_placeholder("Por ejemplo").fill("¿Está clara la guía?")
    page.get_by_role("button", name="Convocar la asamblea").click()
    expect(page).to_have_url(re.compile(r"#/revision/\d+$"))
    review_id = int(page.url.rsplit("/", 1)[1])
    with server.db() as conn:
        paths = [r[0] for r in conn.execute("SELECT path FROM review_file WHERE review_id = ?", (review_id,))]
    assert paths == ["docs/guide.md"]


def test_a_decision_written_as_a_question_is_pointed_out(app_page):
    page = app_page
    page.get_by_role("button", name="Validar una decisión").click()
    expect(page.get_by_text(re.compile(r"Escribe cada decisión como una afirmación"))).to_be_visible()
    decision = page.get_by_label("La decisión que quieres validar")
    decision.fill("Es un juego que tendrá público o no")
    decision.blur()
    expect(page.get_by_text(re.compile(r"^Parece una pregunta"))).to_be_visible()
    decision.fill("El precio será 4,99 €")
    decision.blur()
    expect(page.get_by_text(re.compile(r"^Parece una pregunta"))).to_be_hidden()


def test_the_minutes_show_the_final_text_and_what_it_cost(app_page, server):
    page = app_page
    review_id = convene_by_api(page, server)
    calls = wait_until_stopped(page, server, review_id)["calls_made"]
    page.goto(f"{server.url}/#/revision/{review_id}/acta")
    card = page.locator(".result-card")
    expect(card.locator(".final-proposal")).to_contain_text("Propuesta final")
    expect(card.locator(".spending")).to_contain_text(f"Gasto {calls} llamadas")


def test_with_claude_code_what_does_not_fit_is_opened_on_request(app_page, server, tmp_path, fake_claude):
    page = app_page
    repo = tmp_path / "repo"
    repo.mkdir()
    for name in ("a.py", "b.py", "c.py"):
        (repo / name).write_text("x = 1\n" * 8_000, encoding="utf-8")  # 48 KB each
    created = page.request.post(
        f"{server.url}/api/workspaces/1/projects",
        data={"name": "Grande", "folders": [str(repo)]},
        headers=WRITE,
    ).json()
    page.request.post(
        f"{server.url}/api/workspaces/1/connections", data={"name": "Claude", "model": "haiku"}, headers=WRITE
    )
    page.goto(f"{server.url}/#/proyecto/{created['id']}")
    expect(page.get_by_role("heading", name="Grande", exact=True)).to_be_visible()
    page.get_by_role("button", name="Todo", exact=True).click()
    expect(page.get_by_text(re.compile(r"No caben y no se envían 1"))).to_be_visible()

    page.locator(".connection-picker select").select_option(label="Claude (Claude Code)")
    expect(page.get_by_text(re.compile(r"No caben enteros 1: c.py"))).to_be_visible()
    expect(page.get_by_text(re.compile(r"No caben y no se envían"))).to_have_count(0)

    # A larger budget sends them all whole.
    page.locator(".options summary").click()
    page.get_by_label("Código enviado entero (KB)").fill("200")
    page.get_by_label("Código enviado entero (KB)").blur()
    expect(page.get_by_text(re.compile(r"No caben enteros"))).to_have_count(0)


def test_many_reviews_keep_the_project_screen_short(app_page, server):
    page = app_page
    for n in range(7):
        convene_by_api(page, server, question=f"Pregunta {n}")
    page.reload()
    rows = page.locator(".review-list li")
    expect(rows).to_have_count(5)
    page.get_by_role("button", name="Ver las 7").click()
    expect(rows).to_have_count(7)
    page.get_by_role("button", name="Ver solo las últimas").click()
    expect(rows).to_have_count(5)


def test_archive_and_delete_reviews_and_projects(app_page, server, tmp_path):
    page = app_page
    kept = convene_by_api(page, server, question="Una para archivar")
    gone = convene_by_api(page, server, question="Una de prueba")
    wait_until_stopped(page, server, kept)
    wait_until_stopped(page, server, gone)

    # Archived: out of the list, apart, and back with one click.
    page.goto(f"{server.url}/#/revision/{kept}/acta")
    page.get_by_role("button", name="Archivar").click()
    expect(page.locator(".badge.archived")).to_have_text("Archivada")
    page.goto(f"{server.url}/#/proyecto/1")
    expect(page.locator(".review-list")).not_to_contain_text("Una para archivar")
    page.get_by_role("button", name="Archivadas (1)").click()
    expect(page.locator(".review-list")).to_contain_text("Una para archivar")

    # A draft is deleted, after confirming.
    page.goto(f"{server.url}/#/revision/{gone}")
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Borrar").click()
    expect(page).to_have_url(re.compile(r"#/proyecto/1$"))
    expect(page.get_by_text("Una de prueba")).to_have_count(0)

    # A whole project goes only once its name is typed.
    created = page.request.post(
        f"{server.url}/api/workspaces/1/projects",
        data={"name": "Para borrar", "folders": [str(tmp_path)]},
        headers=WRITE,
    ).json()
    page.goto(f"{server.url}/#/proyecto/{created['id']}")
    # The screen before stays until this one is drawn: wait for it, or the dialog is the other's.
    expect(page.get_by_role("heading", name="Para borrar", exact=True)).to_be_visible()
    page.get_by_role("button", name="Editar proyecto").click()
    page.get_by_text("Archivar o borrar el proyecto").click()
    delete = page.get_by_role("button", name="Borrar el proyecto")
    expect(delete).to_be_disabled()
    page.get_by_label("Para borrarlo, escribe su nombre: Para borrar").fill("Para borrar")
    delete.click()
    expect(page).to_have_url(re.compile(r"#/proyecto/1$"))
    expect(page.locator("#menu")).not_to_contain_text("Para borrar")


def test_an_archived_project_leaves_the_menu_and_comes_back(app_page, server):
    page = app_page
    page.get_by_role("button", name="Editar proyecto").click()
    page.get_by_text("Archivar o borrar el proyecto").click()
    page.get_by_role("button", name="Archivar el proyecto").click()
    expect(page.get_by_text(re.compile(r"^Proyecto archivado"))).to_be_visible()
    expect(page.locator("#menu .archived-projects summary")).to_have_text("Archivados (1)")
    page.get_by_role("button", name="Recuperar").click()
    expect(page.get_by_text(re.compile(r"^Proyecto archivado"))).to_have_count(0)
    expect(page.locator("#menu .archived-projects")).to_have_count(0)


def test_leaving_a_screen_closes_its_dialogs(app_page, server):
    page = app_page
    page.get_by_role("button", name="Editar proyecto").click()
    expect(page.locator("dialog")).to_be_visible()
    page.evaluate("location.hash = '#/conexiones'")
    expect(page).to_have_url(re.compile(r"#/conexiones$"))
    expect(page.locator("dialog")).to_have_count(0)

    # The browser's back and forward buttons too, with the speaker picker open.
    page.go_back()
    expect(page).to_have_url(re.compile(r"#/proyecto/1$"))
    page.get_by_role("button", name="Cambiar").click()
    expect(page.locator("dialog")).to_be_visible()
    page.go_forward()
    expect(page).to_have_url(re.compile(r"#/conexiones$"))
    expect(page.locator("dialog")).to_have_count(0)


def test_the_theme_is_chosen_in_the_menu_and_kept(app_page):
    page = app_page
    html = page.locator("html")
    page.emulate_media(color_scheme="light")
    expect(html).to_have_attribute("data-theme", "light")

    page.get_by_role("button", name="Oscuro").click()
    expect(html).to_have_attribute("data-theme", "dark")
    page.reload()
    expect(html).to_have_attribute("data-theme", "dark")
    expect(page.get_by_role("button", name="Oscuro")).to_have_attribute("aria-pressed", "true")

    # "Auto" follows the system again, also when the system changes.
    page.get_by_role("button", name="Auto").click()
    expect(html).to_have_attribute("data-theme", "light")
    page.emulate_media(color_scheme="dark")
    expect(html).to_have_attribute("data-theme", "dark")


def test_editing_the_project_keeps_the_files_ticked(app_page):
    page = app_page
    box = page.get_by_role("checkbox", name="notifications.py")
    box.uncheck()
    page.get_by_role("button", name="Editar proyecto").click()
    page.get_by_role("button", name="Guardar", exact=True).click()
    expect(page.locator("dialog")).to_have_count(0)
    expect(page.get_by_role("checkbox", name="DECISIONS.md")).to_be_checked()
    expect(box).not_to_be_checked()


def test_a_folder_added_to_the_project_comes_ticked(app_page, tmp_path):
    page = app_page
    page.get_by_role("checkbox", name="notifications.py").uncheck()
    extra = tmp_path / "notas"
    extra.mkdir()
    (extra / "IDEAS.md").write_text("# Ideas\n", encoding="utf-8")
    page.get_by_role("button", name="Editar proyecto").click()
    folders = page.get_by_label("Carpetas que se leen, una por línea")
    folders.fill(folders.input_value() + "\n" + str(extra))
    page.get_by_role("button", name="Guardar", exact=True).click()
    expect(page.locator("dialog")).to_have_count(0)
    # The new file comes ticked (it fits); the one the person unticked stays unticked.
    expect(page.get_by_role("checkbox", name="IDEAS.md")).to_be_checked()
    expect(page.get_by_role("checkbox", name="notifications.py")).not_to_be_checked()


def test_the_keyboard_keeps_its_place_when_the_screen_is_drawn_again(app_page):
    page = app_page
    # Ticking a file redraws the project screen; the same box keeps the focus.
    box = page.get_by_role("checkbox", name="notifications.py")
    box.focus()
    page.evaluate("document.activeElement.dataset.before = 'yes'")
    page.keyboard.press("Space")
    expect(box).not_to_be_checked()
    # Wait until the old box is gone: the screen was drawn again with the new estimate.
    expect(page.locator("[data-before]")).to_have_count(0)
    expect(box).to_be_focused()
    page.keyboard.press("Space")
    expect(box).to_be_checked()


def test_each_kind_of_review_says_when_to_choose_it(app_page):
    page = app_page
    hint = page.locator("#review-type-hint")
    expect(hint).to_contain_text("revisar algo que ya existe")
    page.get_by_role("button", name="Valorar una idea").click()
    expect(hint).to_contain_text("algo que aún no existe")
    expect(page.get_by_placeholder(re.compile(r"reservar libros desde el móvil"))).to_be_visible()
    page.get_by_role("button", name="Validar una decisión").click()
    expect(hint).to_contain_text("una decisión que ya has tomado")


def test_a_speaker_model_shows_on_their_card_and_is_not_changed_when_convening(app_page):
    page = app_page
    page.locator(".speakers .people .participant", has_text="Amaia").hover()
    expect(page.locator(".participant-card")).to_contain_text("Modelo: Sonnet")
    expect(page.locator(".speakers select")).to_have_count(0)


def test_the_minutes_book_follows_tasks_and_decisions(app_page, server):
    page = app_page
    review_id = convene_by_api(page, server)
    wait_until_stopped(page, server, review_id)
    page.goto(f"{server.url}/#/proyecto/1/actas")
    expect(page.get_by_role("heading", name="Libro de actas")).to_be_visible()
    expect(page.locator(".book-entry")).to_contain_text("Sin aprobar")
    expect(page.locator(".book-side")).to_contain_text("Nada pendiente")

    assert page.request.post(f"{server.url}/api/reviews/{review_id}/approve", headers=WRITE).ok
    page.reload()
    entry = page.locator(".book-entry")
    expect(entry).to_contain_text("N.º 1")
    tasks = page.locator(".book-side .book-task")
    count = tasks.count()
    assert count > 0
    tasks.first.get_by_role("button", name="Hecho").click()
    expect(tasks).to_have_count(count - 1)

    entry.get_by_role("button", name="Revisar más adelante").click()
    entry.get_by_label("¿Salió bien?").select_option("worked")
    entry.get_by_label("Qué pasó").fill("Nadie se quejó")
    entry.get_by_role("button", name="Guardar", exact=True).click()
    expect(entry).to_contain_text("Salió bien Nadie se quejó")

    page.get_by_label("Buscar en las actas").fill("palabraquenoesta")
    expect(page.get_by_text("Ninguna acta dice eso.")).to_be_visible()
    # The menu takes you there from the project.
    page.goto(f"{server.url}/#/proyecto/1")
    page.get_by_role("link", name="Libro de actas").click()
    expect(page).to_have_url(re.compile(r"#/proyecto/1/actas$"))


def test_profiles_are_duplicated_changed_written_freely_and_deleted(app_page, server):
    page = app_page
    page.get_by_role("link", name="Participantes").click()
    expect(page).to_have_url(re.compile(r"#/participantes$"))
    page.locator(".catalogue-card", has_text="Amaia").click()
    panel = page.locator(".profile-panel")
    expect(panel).to_contain_text("Ficha de serie")
    panel.get_by_role("button", name="Duplicar para cambiarla").click()
    expect(panel).to_contain_text("Ingeniera de QA · Tuya")
    # The model changes in the profile itself, without opening the form.
    panel.get_by_label("Modelo de Claude").select_option("opus")
    expect(panel).to_contain_text("Modelo cambiado.")
    expect(page.locator(".catalogue-card.on")).to_contain_text("Opus")
    panel.get_by_role("button", name="Cambiar la ficha").click()
    panel.get_by_label("Rol corto").fill("QA prudente")
    panel.get_by_label("Modelo de Claude").select_option("haiku")
    panel.get_by_role("button", name="Guardar", exact=True).click()
    expect(panel).to_contain_text("Ficha guardada.")
    expect(panel).to_contain_text("QA prudente")
    expect(panel).to_contain_text("Haiku")

    page.get_by_role("button", name="Escribir en texto libre").click()
    panel.get_by_label("Nombre").fill("Maddi")
    panel.get_by_label("Cómo es este participante").fill("Mira siempre cuánto cuesta mantenerlo.")
    panel.get_by_role("button", name="Guardar", exact=True).click()
    expect(panel).to_contain_text("Ficha creada.")
    expect(page.locator(".catalogue-card", has_text="Maddi")).to_be_visible()

    page.once("dialog", lambda dialog: dialog.accept())
    panel.get_by_role("button", name="Borrar").click()
    expect(panel).to_contain_text("Ficha de Maddi borrada.")
    expect(page.locator(".catalogue-card", has_text="Maddi")).to_have_count(0)


def test_face_styles_choose_hair_but_never_the_wrong_kind(app_page):
    counts = app_page.evaluate(
        """async () => {
            const { faceSvg } = await import("/static/js/faces.js");
            const beard = "M29 57 C29 80";
            const moustache = "M38 66 C42 61";
            const long = "M20 46 C14 10";
            const count = { feminineFacial: 0, masculineLong: 0, anyFacial: 0 };
            for (let i = 0; i < 200; i++) {
                const html = (style) => faceSvg(`seed-${i}`, null, style).outerHTML;
                const f = html("feminine"), m = html("masculine"), a = html("");
                if (f.includes(beard) || f.includes(moustache)) count.feminineFacial++;
                if (m.includes(long)) count.masculineLong++;
                if (a.includes(beard) || a.includes(moustache)) count.anyFacial++;
            }
            return count;
        }"""
    )
    assert counts["feminineFacial"] == 0 and counts["masculineLong"] == 0
    assert counts["anyFacial"] > 0  # Left to chance, anything can still appear.


def test_the_speaker_picker_is_alphabetical_and_searches_name_and_role(app_page):
    app_page.get_by_role("button", name="Cambiar").first.click()
    dialog = app_page.locator("dialog[open]")
    names = [n.strip() for n in dialog.locator(".catalogue-card strong").all_inner_texts()]
    assert names == sorted(names, key=lambda n: n.lower().replace("ñ", "n"))
    search = dialog.get_by_role("searchbox", name="Buscar por nombre o rol")
    # By role, without accents: «seguridad» finds Edurne.
    search.fill("seguridad")
    expect(dialog.locator(".catalogue li:visible")).to_have_count(1)
    expect(dialog.locator(".catalogue li:visible")).to_contain_text("Edurne")
    # By name, without the ñ: «inaki» finds Iñaki.
    search.fill("inaki")
    expect(dialog.locator(".catalogue li:visible")).to_contain_text("Iñaki")
    search.fill("nadie se llama así")
    expect(dialog.get_by_text("Nadie con ese nombre o rol.")).to_be_visible()


def test_a_library_links_a_folder_and_lists_its_documents(app_page, tmp_path):
    notes = tmp_path / "notas"
    (notes / ".obsidian").mkdir(parents=True)
    (notes / "avisos.md").write_text("# Avisos\n\nNunca enviamos SMS.\n", encoding="utf-8")
    (notes / ".obsidian" / "ajustes.md").write_text("# Ajustes\n", encoding="utf-8")
    app_page.get_by_role("link", name="Bibliotecas").click()
    app_page.get_by_label("Nombre").fill("Normas")
    app_page.get_by_role("button", name="Crear la biblioteca").click()
    app_page.get_by_label("Enlazar una carpeta").fill(str(notes))
    app_page.get_by_role("button", name="Enlazar", exact=True).click()
    # The tool folder is skipped; the interface says the files are not touched.
    expect(app_page.locator(".document-table tbody tr")).to_have_count(1)
    expect(app_page.get_by_text("Avisos", exact=True)).to_be_visible()
    expect(app_page.get_by_text("Tus ficheros no se tocan", exact=False)).to_be_visible()
    app_page.get_by_role("checkbox", name="obsoleto").check()
    expect(app_page.locator(".document-table tr.obsolete")).to_have_count(1)

    # The project uses it, and the document can be unticked when convening.
    app_page.get_by_role("link", name="Asambleas", exact=True).click()
    app_page.get_by_role("button", name="Editar proyecto").click()
    app_page.locator("dialog[open]").get_by_label("Normas").check()
    app_page.locator("dialog[open]").get_by_role("button", name="Guardar", exact=True).click()
    # Obsolete documents are not offered.
    expect(app_page.locator(".library-docs")).to_have_count(0)


def test_a_team_made_in_participants_is_the_usual_one_of_a_project(app_page, server):
    # Made in Participantes, for every project.
    app_page.goto(f"{server.url}#/participantes")
    app_page.get_by_role("button", name="Equipos", exact=True).click()
    app_page.get_by_role("button", name="+ Nuevo equipo").click()
    app_page.get_by_label("Nombre del equipo").fill("Revisión técnica")
    panel = app_page.locator(".profile-panel")
    for name in ("Edurne", "Mikel"):
        panel.locator(".catalogue-card").filter(has_text=name).first.click()
    expect(panel.get_by_text("2 de 8 elegidos")).to_be_visible()
    panel.get_by_role("button", name="Guardar").click()
    card = app_page.locator(".team-card").filter(has_text="Revisión técnica")
    expect(card).to_contain_text("Aún no lo usa ningún proyecto.")

    # Chosen in the project, as its usual one: its members come chosen when convening.
    app_page.goto(f"{server.url}#/proyecto/1")
    expect(app_page.get_by_text("Este proyecto no tiene equipos.")).to_be_visible()
    app_page.get_by_role("button", name="Editar proyecto").click()
    dialog = app_page.locator("dialog[open]")
    dialog.locator(".team-choice-row").filter(has_text="Revisión técnica").get_by_label("Habitual").check()
    dialog.get_by_role("button", name="Guardar", exact=True).click()
    team = app_page.get_by_role("button", name="Revisión técnica")
    expect(team).to_be_visible()
    app_page.reload()
    expect(app_page.locator(".speakers .people li")).to_have_count(2)
    expect(app_page.get_by_role("button", name="Revisión técnica")).to_have_attribute("aria-pressed", "true")


def test_a_question_is_saved_as_a_template_and_used_again(app_page):
    app_page.once("dialog", lambda d: d.accept("Dependencia nueva"))
    app_page.get_by_role("button", name="Validar una decisión").click()
    app_page.locator(".main-card textarea").first.fill("¿Añadimos la librería X?")
    app_page.get_by_role("button", name="Guardar como plantilla").click()
    expect(app_page.get_by_text("Plantilla «Dependencia nueva» guardada.")).to_be_visible()
    app_page.reload()
    app_page.get_by_label("Partir de una plantilla").select_option(label="Dependencia nueva")
    expect(app_page.locator(".main-card textarea").first).to_have_value("¿Añadimos la librería X?")
    validate = app_page.get_by_role("button", name="Validar una decisión")
    expect(validate).to_have_attribute("aria-pressed", "true")


def test_after_the_debate_everyone_answers_a_question_side_by_side(app_page, server):
    review_id = convene_by_api(app_page, server)
    app_page.goto(f"{server.url}#/revision/{review_id}")
    expect(app_page.get_by_role("link", name="Ver el acta")).to_be_visible(timeout=60_000)
    app_page.get_by_role("link", name="Ver el acta").click()
    app_page.get_by_label("Pregunta a").select_option("all")
    app_page.get_by_label("Tu pregunta").fill("¿Qué haríais primero?")
    app_page.get_by_role("button", name="Preguntar").click()
    question = app_page.locator(".question").filter(has_text="¿Qué haríais primero?")
    expect(question.locator(".answer")).to_have_count(3, timeout=20_000)
    expect(question.get_by_text("A todos los ponentes:")).to_be_visible()


def test_the_room_lists_the_findings_and_the_minutes_what_only_one_saw(app_page, server):
    review_id = convene_by_api(app_page, server, rounds=2, close_early=False)
    wait_until_stopped(app_page, server, review_id)
    app_page.goto(f"{server.url}/#/revision/{review_id}")
    findings = app_page.locator("section.findings")
    expect(findings.locator("summary")).to_contain_text("Hallazgos")
    findings.locator("summary").click()
    expect(findings.locator(".finding").first).to_contain_text("Lo señaló:")
    # What a speaker says about a finding is shown with their statement, and leads to it.
    app_page.locator(".statements summary", has_text="Ronda 1").click()
    app_page.locator(".stance.on-finding a").first.click()
    expect(findings.locator(".finding").first).to_be_in_viewport()
    app_page.goto(f"{server.url}/#/revision/{review_id}/acta")
    # The detail is folded under what it takes to decide.
    expect(app_page.get_by_role("heading", name="Lo que solo vio uno")).to_be_hidden()
    app_page.locator("details.annex > summary").click()
    expect(app_page.get_by_role("heading", name="Lo que solo vio uno")).to_be_visible()
    # What became of the findings is drawn: one bar per origin, each part with its count.
    flow = app_page.locator(".section-findings .flow")
    expect(flow.locator(".flow-origin")).to_contain_text("de los informes previos")
    expect(flow.locator(".flow-part").first).to_have_attribute("title", re.compile(r"hallazgos \d"))
    # Which parts there are depends on what the sample speakers happened to say.
    legend = re.compile("Comprobados por otro|Nadie más dijo nada")
    expect(flow.locator(".flow-legend")).to_contain_text(legend)
    # What the debate added is three steps joined by arrows, with the sentences folded.
    steps = app_page.locator(".section-contribution .steps")
    expect(steps.locator(".step")).to_have_count(3)
    expect(steps.locator(".step-title").first).to_have_text("Informes previos")
    expect(app_page.get_by_role("heading", name="Qué aportó el debate")).to_be_visible()


def test_convening_can_keep_every_round(app_page):
    app_page.locator("details.options summary").click()
    box = app_page.get_by_label("Pasar a la votación si no queda nada que debatir")
    expect(box).to_be_checked()


def test_the_room_says_when_it_loses_the_app(app_page, server):
    review_id = convene_by_api(app_page, server, rounds=1)
    wait_until_stopped(app_page, server, review_id)
    app_page.route("**/api/reviews/*/events", lambda route: route.abort())
    app_page.goto(f"{server.url}/#/revision/{review_id}")
    notice = app_page.get_by_text("Se ha perdido la conexión con la app")
    expect(notice).to_be_visible()
    # The browser tries again by itself: once the app answers, the notice goes.
    app_page.unroute("**/api/reviews/*/events")
    expect(notice).to_be_hidden(timeout=15_000)
