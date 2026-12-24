"""The API the page uses: projects, convening, the live review and the minutes."""

import asyncio

import pytest

from asamblea.web.events import EventBroker
from asamblea.web.routes.reviews import _sse

WRITE = {"X-Asamblea": "1"}


def run_async(coroutine):
    """asyncio.run in a thread of its own: the browser tests leave a loop in this one."""
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(1) as pool:
        return pool.submit(asyncio.run, coroutine).result()


@pytest.fixture
def sample(client):
    """The sample project created on first start, with its workspace."""
    workspace = client.get("/api/workspaces").json()[0]
    [project] = client.get(f"/api/workspaces/{workspace['id']}/projects").json()
    return workspace, project


def convene(client, project, **overrides):
    body = {
        "project_id": project["id"],
        "question": "¿Están bien resueltos los recordatorios?",
        "review_type": "code_review",
        "agenda": [{"title": "Recordatorios"}],
        "speaker_ids": ["senior-developer", "security", "qa"],
        "connection_id": project["default_connection_id"],
        "rounds": 1,
        "pause_between_rounds": False,
        "deep_reading": False,
        "close_early": False,
        **overrides,
    }
    return client.post("/api/reviews", json=body, headers=WRITE)


def run_to_stop(client, review_id):
    client.app.state.jobs.wait(review_id, timeout=30)
    return client.get(f"/api/reviews/{review_id}").json()


# --- projects --------------------------------------------------------------------------


def test_first_start_has_a_sample_project_with_the_demo_connection(sample):
    _, project = sample
    assert project["name"] == "Proyecto de ejemplo"
    assert project["default_connection_id"] is not None
    assert len(project["folders"]) == 1


def test_create_and_edit_a_project(client, sample, tmp_path):
    workspace, _ = sample
    url = f"/api/workspaces/{workspace['id']}/projects"
    created = client.post(url, json={"name": "Nuevo", "folders": [str(tmp_path)]}, headers=WRITE)
    assert created.status_code == 201
    project = created.json()
    # It gets the workspace's connection, so it can convene straight away.
    assert project["default_connection_id"] is not None

    edited = client.put(
        f"/api/projects/{project['id']}",
        json={"name": "Renombrado", "packs": ["games"], "ignore_patterns": ["*.lock"]},
        headers=WRITE,
    ).json()
    assert (edited["name"], edited["packs"], edited["folders"]) == ("Renombrado", ["games"], [])
    assert edited["ignore_patterns"] == ["*.lock"]


def test_a_project_name_in_use_is_explained(client, sample):
    workspace, project = sample
    url = f"/api/workspaces/{workspace['id']}/projects"
    repeated = client.post(url, json={"name": project["name"]}, headers=WRITE)
    assert repeated.status_code == 422
    assert project["name"] in repeated.json()["detail"]["message"]

    other = client.post(url, json={"name": "Otro"}, headers=WRITE).json()
    renamed = client.put(f"/api/projects/{other['id']}", json={"name": project["name"]}, headers=WRITE)
    assert renamed.status_code == 422
    # Keeping its own name is fine.
    kept = client.put(f"/api/projects/{other['id']}", json={"name": "Otro"}, headers=WRITE)
    assert kept.status_code == 200


def test_project_with_a_missing_folder_is_rejected(client, sample, tmp_path):
    workspace, _ = sample
    response = client.post(
        f"/api/workspaces/{workspace['id']}/projects",
        json={"name": "Roto", "folders": [str(tmp_path / "no-existe")]},
        headers=WRITE,
    )
    assert response.status_code == 422
    assert "no-existe" in response.json()["detail"]


def test_project_files_are_listed_and_only_the_ticked_ones_are_sent(client, sample):
    _, project = sample
    listing = client.get(f"/api/projects/{project['id']}/files").json()
    paths = [f["path"] for f in listing["files"]]
    assert paths == ["DECISIONS.md", "notifications.py"]
    assert all(f["size"] > 0 for f in listing["files"]) and listing["budget"] > 0
    view = convene(client, project, included_paths=["notifications.py"]).json()
    client.app.state.jobs.wait(view["id"], timeout=30)
    log = client.get(f"/api/reviews/{view['id']}/log.jsonl").text
    assert "notifications.py" in log and "# Decisiones de la biblioteca" not in log


# --- convening -----------------------------------------------------------------------


def test_preview_estimates_calls_and_missing_viewpoints(client):
    body = client.post(
        "/api/reviews/preview",
        json={"review_type": "code_review", "speaker_ids": ["senior-developer", "qa"], "rounds": 2,
              "deep_reading": False},
        headers=WRITE,
    ).json()
    assert body["estimated_calls"] == 2 + 1 + 4 + 1
    labels = [m["label"] for m in body["missing_viewpoints"]]
    assert labels and all(isinstance(label, str) for label in labels)


def test_preview_with_a_deep_reading_counts_one_call_instead_of_the_reports(client):
    body = client.post(
        "/api/reviews/preview",
        json={"review_type": "code_review", "speaker_ids": ["senior-developer", "qa"], "rounds": 2},
        headers=WRITE,
    ).json()
    assert (body["reading_calls"], body["estimated_calls"]) == (1, 1 + 4 + 1)


def test_keeping_the_reading_goes_to_the_minutes(client, sample):
    _, project = sample
    review_id = convene(client, project, deep_reading=True).json()["id"]
    view = run_to_stop(client, review_id)
    assert (view["status"], view["phase"], view["calls_made"]) == ("awaiting_person", "read", 1)
    assert view["reading"]["summary"]
    url = f"/api/reviews/{review_id}"
    kept = client.post(f"{url}/keep-reading", headers=WRITE).json()
    assert (kept["status"], kept["calls_made"]) == ("minutes_draft", 1)
    # Once kept, it cannot be taken to the assembly.
    assert client.post(f"{url}/continue", headers=WRITE).status_code == 409


def test_taking_the_reading_to_the_assembly_runs_the_rounds(client, sample):
    _, project = sample
    review_id = convene(client, project, deep_reading=True).json()["id"]
    run_to_stop(client, review_id)
    client.post(f"/api/reviews/{review_id}/continue", headers=WRITE)
    view = run_to_stop(client, review_id)
    assert view["status"] == "minutes_draft", view["stop_reason"]
    assert view["calls_made"] == 1 + 3 + 1  # The reading, one round and the minutes.
    assert all(s["round"] > 0 for s in view["statements"])  # Nobody wrote a report.


CODE_AND_DOCS = [
    {"path": "src/app/server.py", "size": 30_000},
    {"path": "web/static/app.js", "size": 8_000},
    {"path": "docs/decisions.md", "size": 2_000},
]


def test_preview_says_who_searches_the_internet_and_if_nobody_reads_in_depth(client):
    def preview(*speakers, files=CODE_AND_DOCS):
        body = {"review_type": "assess_idea", "speaker_ids": list(speakers), "rounds": 1, "files": files,
                "deep_reading": deep_reading}
        return client.post("/api/reviews/preview", json=body, headers=WRITE).json()

    deep_reading = False
    outside = preview("end-user", "architect", "alternatives")
    assert outside["nobody_reads_deep"] and outside["searching_web"] == ["Nahia"]
    # Nahia reads nothing; security reads code and searches too, and that is said apart.
    assert outside["reading_and_searching"] == []
    assert len(preview("security", "senior-developer")["reading_and_searching"]) == 1
    deep = preview("end-user", "architect", "senior-developer")
    assert not deep["nobody_reads_deep"] and deep["searching_web"] == []
    # A single deep reader is pointed out: what she misses, nobody sees. Two are not.
    assert deep["one_reads_deep"] == "Miren" and outside["one_reads_deep"] is None
    assert preview("senior-developer", "qa")["one_reads_deep"] is None
    # Those who do not read the code cost far less; searching the internet costs more.
    assert preview("end-user", "architect", "theme-fan")["estimated_tokens"] < deep["estimated_tokens"]
    assert outside["estimated_tokens"] > preview("end-user", "architect", "theme-fan")["estimated_tokens"]
    # The UX designer reads only the interface and the documents: less than the senior.
    ux = preview("end-user", "architect", "ux-designer")
    assert ux["estimated_tokens"] < deep["estimated_tokens"]
    # After a deep reading there are no initial reports, so nobody searches.
    deep_reading = True
    assert preview("end-user", "architect", "alternatives")["searching_web"] == []


def test_preview_says_who_has_nothing_to_read(client):
    def preview(files):
        speakers = ["operations", "technical-writer", "end-user"]
        body = {"review_type": "assess_idea", "speaker_ids": speakers, "files": files}
        return client.post("/api/reviews/preview", json=body, headers=WRITE).json()

    # Only documents: the DevOps engineer reads configuration and server code, of which there is none.
    only_docs = preview([{"path": "docs/idea.md", "size": 3_000}])
    assert only_docs["nothing_to_read"] == ["Itziar"]
    # Nothing ticked: an idea without files is normal, nobody is warned.
    assert preview([])["nothing_to_read"] == []


def test_convene_error_has_a_code_and_a_message(client, sample):
    _, project = sample
    response = convene(client, project, speaker_ids=["qa"])
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "speaker_count" and "ponentes" in detail["message"]


def test_convene_runs_the_review_in_the_background(client, sample):
    _, project = sample
    response = convene(client, project)
    assert response.status_code == 201
    view = run_to_stop(client, response.json()["id"])
    assert view["status"] == "minutes_draft" and view["is_running"] is False
    assert view["connection_kind"] == "demo"
    assert view["phase"] == "minutes"
    # 3 reports + 1 proposal + 3 statements + 1 minutes.
    assert view["calls_made"] == view["estimated_calls"] == 8
    assert view["items"][0]["outcome"] is not None

    listed = client.get(f"/api/projects/{project['id']}/reviews").json()
    assert listed[0]["id"] == view["id"] and listed[0]["status"] == "minutes_draft"


def test_the_person_takes_the_floor_between_rounds(client, sample):
    _, project = sample
    review_id = convene(client, project, rounds=2, pause_between_rounds=True).json()["id"]
    view = run_to_stop(client, review_id)
    assert view["status"] == "awaiting_person" and view["rounds_allowed"] == 1

    url = f"/api/reviews/{review_id}"
    view = client.post(f"{url}/floor", json={"text": "Hay 300 socios."}, headers=WRITE).json()
    assert view["notes"][0]["text"] == "Hay 300 socios."

    client.post(f"{url}/continue", headers=WRITE)
    view = run_to_stop(client, review_id)
    assert view["status"] == "minutes_draft"
    # Continuing again is not possible now.
    assert client.post(f"{url}/continue", headers=WRITE).status_code == 409


def test_adjourn_votes_in_a_closing_round_and_goes_to_the_minutes(client, sample):
    _, project = sample
    review_id = convene(client, project, rounds=3, pause_between_rounds=True).json()["id"]
    run_to_stop(client, review_id)
    client.post(f"/api/reviews/{review_id}/adjourn", headers=WRITE)
    view = run_to_stop(client, review_id)
    assert view["status"] == "minutes_draft" and view["adjourned"] is True
    assert {s["round"] for s in view["statements"]} == {0, 1, 2}
    assert view["rounds_planned"] == 2


def test_call_limit_stops_and_can_be_lifted(client, sample):
    _, project = sample
    review_id = convene(client, project, max_calls=2).json()["id"]
    view = run_to_stop(client, review_id)
    assert (view["status"], view["stop_reason"], view["calls_made"]) == ("interrupted", "call_limit", 2)

    url = f"/api/reviews/{review_id}"
    client.post(f"{url}/call-limit", json={"max_calls": None}, headers=WRITE)
    client.post(f"{url}/run", headers=WRITE)
    view = run_to_stop(client, review_id)
    # Resumed without repeating anything.
    assert view["status"] == "minutes_draft" and view["calls_made"] == 8

    # Once finished, the cap no longer changes; and it is never below one call.
    assert client.post(f"{url}/call-limit", json={"max_calls": 50}, headers=WRITE).status_code == 409


def test_a_call_cap_is_at_least_one_call(client, sample):
    _, project = sample
    review_id = convene(client, project, max_calls=1).json()["id"]
    run_to_stop(client, review_id)
    url = f"/api/reviews/{review_id}/call-limit"
    assert client.post(url, json={"max_calls": -5}, headers=WRITE).status_code == 422
    assert client.post(url, json={"max_calls": 0}, headers=WRITE).status_code == 422


def test_unknown_things_answer_404(client):
    assert client.get("/api/workspaces/999/projects").status_code == 404
    assert client.get("/api/workspaces/999/connections").status_code == 404
    assert client.get("/api/projects/999/reviews").status_code == 404
    assert client.put("/api/reviews/999/follow-up", json={}, headers=WRITE).status_code == 404
    assert client.get("/api/reviews/999/events").status_code == 404


def test_a_project_folder_must_be_a_full_path(client, sample, tmp_path):
    _, project = sample
    url = f"/api/projects/{project['id']}"
    for folder in ["", "relativa", "./code"]:
        answer = client.put(url, json={"name": project["name"], "folders": [folder]}, headers=WRITE)
        assert answer.status_code == 422, folder


def test_unknown_review(client):
    assert client.get("/api/reviews/999").status_code == 404
    assert client.get("/api/reviews/999/minutes").status_code == 404


# --- minutes -----------------------------------------------------------------------------


def test_minutes_vote_decide_and_approve(client, sample):
    _, project = sample
    review_id = convene(client, project).json()["id"]
    view = run_to_stop(client, review_id)
    url = f"/api/reviews/{review_id}"

    item_id = view["items"][0]["id"]
    view = client.post(
        f"{url}/vote", json={"agenda_item_id": item_id, "vote": "against", "reason": "Falta X"},
        headers=WRITE,
    ).json()
    assert [v["vote"] for v in view["votes"] if v["voter_kind"] == "person"] == ["against"]

    record = client.post(
        f"{url}/decision", json={"decision": "accepted", "reason": "Me convence"}, headers=WRITE
    ).json()
    assert record["decision"] == "accepted" and "Me convence" in record["markdown"]

    record = client.post(f"{url}/approve", headers=WRITE).json()
    assert record["status"] == "approved"

    # Approved minutes never change.
    assert client.put(f"{url}/minutes", json={"markdown": "otro"}, headers=WRITE).status_code == 409
    assert client.post(f"{url}/decision", json={"decision": "rejected"}, headers=WRITE).status_code == 409

    download = client.get(f"{url}/minutes.md")
    assert download.headers["content-type"].startswith("text/markdown")
    assert download.text == record["markdown"]
    log = client.get(f"{url}/log.jsonl").text.strip().splitlines()
    assert len(log) == view["calls_made"]


def test_editing_the_draft_keeps_the_text(client, sample):
    _, project = sample
    review_id = convene(client, project).json()["id"]
    run_to_stop(client, review_id)
    record = client.put(
        f"/api/reviews/{review_id}/minutes", json={"markdown": "# Mi acta"}, headers=WRITE
    ).json()
    assert record["markdown"] == "# Mi acta" and record["is_edited"] is True


def test_writes_need_the_app_header_on_reviews(client, sample):
    _, project = sample
    body = {"review_type": "code_review", "speaker_ids": []}
    assert client.post("/api/reviews/preview", json=body).status_code == 403


# --- the page and the live view --------------------------------------------------------


def test_page_and_static_files_are_served(client):
    page = client.get("/")
    assert '<script type="module" src="/static/js/main.js">' in page.text
    script = client.get("/static/js/dom.js")
    assert script.status_code == 200 and script.headers["cache-control"] == "no-cache"
    assert client.get("/static/css/app.css").status_code == 200
    assert client.get("/static/fonts/figtree-latin-400.woff2").status_code == 200


def test_the_page_never_uses_inner_html():
    # Model text must be shown as text. Nothing in the page builds HTML from strings.
    from asamblea.web.app import STATIC_DIR

    for path in (STATIC_DIR / "js").rglob("*.js"):
        source = path.read_text(encoding="utf-8")
        for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
            assert forbidden not in source.replace("Nothing in this app uses innerHTML", ""), path


def test_the_page_reads_its_limits_from_the_engine(client):
    from pathlib import Path

    from asamblea.engine import reviews

    limits = client.get("/api/limits").json()
    assert limits["agenda_items"] == reviews.MAX_AGENDA_ITEMS and limits["speakers"] == reviews.MAX_SPEAKERS
    # No copy of them in the page: a number changed in Python would leave the page wrong.
    static = Path(__file__).parent.parent / "src" / "asamblea" / "web" / "static" / "js"
    for path in static.rglob("*.js"):
        assert "const MAX_AGENDA_ITEMS" not in path.read_text(encoding="utf-8"), path
        assert "const MAX_MEMBERS" not in path.read_text(encoding="utf-8"), path


def test_ui_texts_are_served(client):
    texts = client.get("/api/texts").json()
    assert texts["ui"]["project"]["headline"] == "¿Qué llevas a la asamblea?"


def test_broker_delivers_events_from_another_thread():
    async def scenario():
        broker = EventBroker()
        queue = broker.subscribe(7)
        other = broker.subscribe(8)
        await asyncio.to_thread(broker.publish, {"type": "statement_added", "review_id": 7})
        event = await asyncio.wait_for(queue.get(), timeout=2)
        broker.unsubscribe(7, queue)
        broker.publish({"type": "stopped", "review_id": 7})  # Nobody listening: no error.
        return event, other.empty()

    event, other_is_empty = run_async(scenario())
    assert event["type"] == "statement_added" and other_is_empty


def test_sse_format():
    assert _sse({"type": "stopped", "status": "approved"}) == (
        'event: stopped\ndata: {"type": "stopped", "status": "approved"}\n\n'
    )


def test_parallel_requests(client, sample):
    # The page asks for several things at once. Each request has its own connection,
    # opened and used in different server threads.
    from concurrent.futures import ThreadPoolExecutor

    _, project = sample
    urls = [f"/api/projects/{project['id']}", "/api/profiles", "/api/tags", "/api/workspaces"] * 5
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda url: client.get(url).status_code, urls))
    assert codes == [200] * len(urls)


def test_unknown_pack_error_is_in_spanish(client, sample):
    workspace, _ = sample
    response = client.post(
        f"/api/workspaces/{workspace['id']}/projects",
        json={"name": "X", "packs": ["cocina"]},
        headers=WRITE,
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "No existe el paquete de fichas cocina."


def test_a_review_cut_off_by_a_shutdown_can_be_resumed(tmp_path, project_folder):
    # The app closes in the middle of a review; on the next start it shows as stopped.
    from fastapi.testclient import TestClient

    from asamblea.config import Settings
    from asamblea.engine.db import connect
    from asamblea.web.app import create_app

    settings = Settings(data_dir=tmp_path)
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8000") as first:
        project = first.get("/api/workspaces/1/projects").json()[0]
        # Two calls in, as if the app had been closed right then.
        review_id = convene(first, project, max_calls=2).json()["id"]
        first.app.state.jobs.wait(review_id, timeout=30)
    conn = connect(settings.db_path)
    conn.execute(
        "UPDATE review SET status = 'running', stop_reason = NULL, max_calls = NULL WHERE id = ?",
        (review_id,),
    )
    conn.close()

    with TestClient(create_app(settings), base_url="http://127.0.0.1:8000") as second:
        view = second.get(f"/api/reviews/{review_id}").json()
        assert (view["status"], view["stop_reason"]) == ("interrupted", "server_stopped")
        second.post(f"/api/reviews/{review_id}/run", headers=WRITE)
        view = run_to_stop(second, review_id)
        # Finished without repeating the two calls already made.
        assert (view["status"], view["calls_made"]) == ("minutes_draft", 8)


def test_stopped_event_comes_after_the_job_is_forgotten(tmp_path, db, convene):
    # Whoever reacts to "stopped" must already see the review as not running.
    from asamblea.web.jobs import ReviewJobs

    seen = []

    class Recorder(EventBroker):
        def publish(self, event):
            if event["type"] == "stopped":
                seen.append(jobs.is_running(event["review_id"]))

    review_id = convene()
    jobs = ReviewJobs(tmp_path / "test.db", Recorder())
    jobs.start(review_id)
    jobs.wait(review_id, timeout=30)
    assert seen == [False]


# --- second review ----------------------------------------------------------------------


def test_convene_in_a_missing_project_is_not_found(client, sample):
    _, project = sample
    assert convene(client, {**project, "id": 999}).status_code == 404


def test_project_in_a_missing_workspace_is_not_found(client):
    response = client.post("/api/workspaces/999/projects", json={"name": "X"}, headers=WRITE)
    assert response.status_code == 404


def test_blank_project_name_is_rejected(client, sample):
    _, project = sample
    response = client.put(f"/api/projects/{project['id']}", json={"name": "   "}, headers=WRITE)
    assert response.status_code == 422


def test_a_job_that_fails_before_the_runner_starts_is_marked_interrupted(
    tmp_path, db, convene, monkeypatch
):
    from asamblea.web import jobs as jobs_module

    def locked(*args, **kwargs):
        raise jobs_module.sqlite3.OperationalError("database is locked")

    review_id = convene()
    monkeypatch.setattr(jobs_module.ReviewRunner, "run", locked)
    jobs = jobs_module.ReviewJobs(tmp_path / "test.db", EventBroker())
    jobs.start(review_id)
    jobs.wait(review_id, timeout=30)
    row = db.execute("SELECT status, stop_reason FROM review WHERE id = ?", (review_id,)).fetchone()
    assert (row["status"], row["stop_reason"]) == ("interrupted", "internal_error: OperationalError")


def test_publishing_after_the_loop_closed_never_raises():
    broker = EventBroker()

    async def subscribe():
        return broker.subscribe(1)

    run_async(subscribe())  # The loop is closed when this returns.
    broker.publish({"type": "statement_added", "review_id": 1})


def test_person_action_waits_for_no_job(client, sample, monkeypatch):
    # While the review runs, the person's actions are refused.
    import threading

    from asamblea.engine.state import load_review
    from asamblea.web import jobs as jobs_module

    _, project = sample
    review_id = convene(client, project, rounds=2, pause_between_rounds=True).json()["id"]
    jobs = client.app.state.jobs
    run_to_stop(client, review_id)
    with jobs.idle(review_id):
        assert not jobs.is_running(review_id)

    release = threading.Event()

    def held_run(runner, review_id):
        release.wait(10)
        return load_review(runner.conn, review_id)

    monkeypatch.setattr(jobs_module.ReviewRunner, "run", held_run)
    jobs.start(review_id)
    try:
        with pytest.raises(jobs_module.ReviewBusy), jobs.idle(review_id):
            pass
        assert client.post(f"/api/reviews/{review_id}/continue", headers=WRITE).status_code == 409
        # Nor can its project go: the review would lose its rows while it runs.
        busy = client.request(
            "DELETE", f"/api/projects/{project['id']}", json={"name": project["name"]}, headers=WRITE
        )
        assert busy.status_code == 409 and client.get(f"/api/reviews/{review_id}").status_code == 200
        # A wrong name is said first, even while a review runs.
        wrong = client.request(
            "DELETE", f"/api/projects/{project['id']}", json={"name": "otro"}, headers=WRITE
        )
        assert wrong.status_code == 422
    finally:
        release.set()
        jobs.wait(review_id, timeout=10)


# --- connections ---------------------------------------------------------------------


def test_claude_code_connections_are_created_tested_and_removed(client, sample, fake_claude):
    workspace, _ = sample
    created = client.post(
        f"/api/workspaces/{workspace['id']}/connections",
        json={"name": "Claude personal", "model": "haiku", "config_dir": "/home/ane/.claude-p"},
        headers=WRITE,
    )
    assert created.status_code == 201
    connection = created.json()
    assert connection["kind"] == "claude_code"
    assert connection["login_command"].endswith("claude auth login")
    assert "/home/ane/.claude-p" in connection["login_command"]

    account = client.get(f"/api/connections/{connection['id']}/account").json()
    assert account["logged_in"] and account["email"] == "ane@example.org"
    check = client.post(f"/api/connections/{connection['id']}/check", headers=WRITE)
    assert check.status_code == 200 and check.json()["model"] == "claude-test-1"

    again = client.post(
        f"/api/workspaces/{workspace['id']}/connections", json={"name": "Claude personal"}, headers=WRITE
    )
    assert again.status_code == 422 and "Ya hay una conexión" in again.json()["detail"]["message"]

    assert client.delete(f"/api/connections/{connection['id']}", headers=WRITE).status_code == 204
    kinds = [c["kind"] for c in client.get(f"/api/workspaces/{workspace['id']}/connections").json()]
    assert kinds == ["demo"]


def test_a_failing_connection_shows_the_programs_own_message(client, sample, fake_claude, monkeypatch):
    workspace, _ = sample
    connection = client.post(
        f"/api/workspaces/{workspace['id']}/connections", json={"name": "Claude"}, headers=WRITE
    ).json()
    monkeypatch.setenv("FAKE_MODE", "limit")
    check = client.post(f"/api/connections/{connection['id']}/check", headers=WRITE)
    assert check.status_code == 502 and "usage limit reached" in check.json()["detail"]


def test_the_demo_connection_cannot_be_removed(client, sample):
    _, project = sample
    answer = client.delete(f"/api/connections/{project['default_connection_id']}", headers=WRITE)
    assert answer.status_code == 422


def test_preview_estimates_tokens_and_the_default_cap(client, sample, fake_claude):
    workspace, project = sample
    connection = client.post(
        f"/api/workspaces/{workspace['id']}/connections", json={"name": "Claude"}, headers=WRITE
    ).json()
    body = {"review_type": "code_review", "speaker_ids": ["senior-developer", "security", "qa"], "rounds": 1}

    def preview(**extra):
        return client.post("/api/reviews/preview", json={**body, **extra}, headers=WRITE).json()

    demo = preview(connection_id=project["default_connection_id"])
    real = preview(connection_id=connection["id"], files=[{"path": "app.py", "size": 40_000}])
    assert demo["default_max_calls"] is None
    assert real["default_max_calls"] == real["estimated_calls"] + 3
    assert real["estimated_tokens"] > demo["estimated_tokens"]


def test_convening_remembers_the_connection_in_the_project(client, sample, fake_claude):
    workspace, project = sample
    connection = client.post(
        f"/api/workspaces/{workspace['id']}/connections", json={"name": "Claude"}, headers=WRITE
    ).json()
    view = convene(client, project, connection_id=connection["id"]).json()
    assert view["max_calls"] is not None
    assert client.get(f"/api/projects/{project['id']}").json()["default_connection_id"] == connection["id"]


def test_reviews_are_archived_and_deleted_but_approved_minutes_stay(client, sample):
    _, project = sample
    first = convene(client, project).json()["id"]
    second = convene(client, project).json()["id"]
    run_to_stop(client, first)
    run_to_stop(client, second)

    archived = client.post(f"/api/reviews/{first}/archive", json={"archived": True}, headers=WRITE)
    assert archived.json()["archived"] is True
    listed = client.get(f"/api/projects/{project['id']}/reviews").json()
    assert [r["archived"] for r in listed] == [False, True]

    assert client.delete(f"/api/reviews/{second}", headers=WRITE).status_code == 204
    assert client.get(f"/api/reviews/{second}").status_code == 404

    client.post(f"/api/reviews/{first}/approve", headers=WRITE)
    refused = client.delete(f"/api/reviews/{first}", headers=WRITE)
    assert refused.status_code == 409 and "archivarla" in refused.json()["detail"]


def test_a_project_is_deleted_only_with_its_name(client, sample, tmp_path):
    _, project = sample
    review_id = convene(client, project).json()["id"]
    run_to_stop(client, review_id)
    client.post(f"/api/reviews/{review_id}/approve", headers=WRITE)
    url = f"/api/projects/{project['id']}"

    assert client.post(f"{url}/archive", json={"archived": True}, headers=WRITE).json()["archived"]
    wrong = client.request("DELETE", url, json={"name": "otro"}, headers=WRITE)
    assert wrong.status_code == 422 and "no coincide" in wrong.json()["detail"]
    right = client.request("DELETE", url, json={"name": project["name"]}, headers=WRITE)
    assert right.status_code == 204
    assert client.get(url).status_code == 404
    assert client.get(f"/api/reviews/{review_id}").status_code == 404


def test_a_participant_model_is_saved_and_an_unknown_one_refused(client):
    saved = client.put("/api/profiles/qa/model", json={"model": "haiku"}, headers=WRITE)
    assert saved.status_code == 200 and saved.json()["model"] == "haiku"
    refused = client.put("/api/profiles/qa/model", json={"model": "gpt-5"}, headers=WRITE)
    assert refused.status_code == 422 and "no es de Claude" in refused.json()["detail"]["message"]


def test_profiles_are_created_edited_and_deleted_but_builtin_ones_never(client):
    created = client.post(
        "/api/profiles", json={"name": "Nerea", "role": "Prudente con los plazos"}, headers=WRITE
    ).json()
    changes = {"name": "Nerea", "title": "Tech lead", "model": "haiku"}
    edited = client.put(f"/api/profiles/{created['id']}", json=changes, headers=WRITE)
    assert edited.json()["title"] == "Tech lead" and edited.json()["face_seed"] == created["face_seed"]
    assert client.put("/api/profiles/qa", json={"name": "Otra"}, headers=WRITE).status_code == 409
    assert client.delete("/api/profiles/qa", headers=WRITE).status_code == 409
    assert client.delete(f"/api/profiles/{created['id']}", headers=WRITE).status_code == 204
    assert client.get(f"/api/profiles/{created['id']}").status_code == 404


def test_a_profile_is_exported_and_imported_as_a_file(client):
    exported = client.get("/api/profiles/qa/file")
    assert "attachment" in exported.headers["content-disposition"] and "name: Amaia" in exported.text
    imported = client.post("/api/profiles/import", json={"text": exported.text}, headers=WRITE)
    assert imported.status_code == 201 and imported.json()["name"] == "Amaia"
    refused = client.post("/api/profiles/import", json={"text": "hola"}, headers=WRITE)
    assert refused.status_code == 422 and "no es una ficha" in refused.json()["detail"]["message"]


# --- libraries -------------------------------------------------------------------------------


def test_a_library_from_a_folder_to_a_review(client, sample, tmp_path):
    _, project = sample
    folder = tmp_path / "notas"
    folder.mkdir()
    (folder / "avisos.md").write_text("# Avisos\n\nNunca enviamos SMS a los socios.\n", encoding="utf-8")
    created = client.post("/api/workspaces/1/libraries", json={"name": "Normas"}, headers=WRITE).json()
    url = f"/api/libraries/{created['id']}"
    view = client.post(f"{url}/folders", json={"path": str(folder)}, headers=WRITE).json()
    assert [d["title"] for d in view["documents"]] == ["Avisos"]
    # Same name again, or a folder that does not exist: a clear message.
    taken = client.post("/api/workspaces/1/libraries", json={"name": "Normas"}, headers=WRITE)
    assert taken.status_code == 422 and "Normas" in taken.json()["detail"]["message"]
    missing = client.post(f"{url}/folders", json={"path": str(tmp_path / "no")}, headers=WRITE)
    assert missing.status_code == 422

    # A new file is picked up by itself the next time the library is shown.
    (folder / "plazos.md").write_text("# Plazos\n\nTres semanas.\n", encoding="utf-8")
    assert len(client.get(url).json()["documents"]) == 2

    chosen = [{"library_id": created["id"], "whole": True}]
    linked = client.put(f"/api/projects/{project['id']}/libraries", json=chosen, headers=WRITE).json()
    assert len(linked["documents"]) == 2
    review_id = convene(client, project, question="¿Enviamos SMS a los socios?",
                        speaker_ids=["senior-developer", "end-user"]).json()["id"]
    view = run_to_stop(client, review_id)
    assert view["status"] == "minutes_draft"

    # Removing the folder and the library never touches the files.
    client.post(f"{url}/folders/remove", json={"path": str(folder.resolve())}, headers=WRITE)
    assert client.delete(url, headers=WRITE).status_code == 204
    assert (folder / "avisos.md").exists()


def test_a_team_is_saved_and_listed(client):
    teams_url = "/api/workspaces/1/teams"
    body = {"name": "Técnica", "profile_ids": ["qa", "security"]}
    created = client.post(teams_url, json=body, headers=WRITE)
    assert created.status_code == 201
    assert [t["name"] for t in client.get(teams_url).json()] == ["Técnica"]
    taken = client.post(teams_url, json={"name": "técnica", "profile_ids": ["qa"]}, headers=WRITE)
    assert taken.status_code == 422 and "técnica" in taken.json()["detail"]["message"]
    url = f"/api/teams/{created.json()['id']}"
    changed = client.put(url, json={"name": "Técnica", "profile_ids": ["qa"]}, headers=WRITE).json()
    assert changed["profile_ids"] == ["qa"]
    # A project uses it, as its usual one.
    team_id = created.json()["id"]
    project_url = "/api/projects/1/teams"
    used = client.put(project_url, json={"team_ids": [team_id], "usual_team_id": team_id}, headers=WRITE)
    assert used.status_code == 200 and used.json()["usual_team_id"] == team_id
    wrong = client.put(project_url, json={"team_ids": [], "usual_team_id": team_id}, headers=WRITE)
    assert wrong.status_code == 422
    assert client.get("/api/projects/999/teams").status_code == 404
    assert client.delete(url, headers=WRITE).status_code == 204
    assert client.delete(url, headers=WRITE).status_code == 404


def test_questions_after_the_debate_are_answered_in_the_background(client, sample):
    _, project = sample
    review_id = convene(client, project).json()["id"]
    run_to_stop(client, review_id)
    url = f"/api/reviews/{review_id}/questions"
    asked = client.post(url, json={"target": "all", "text": "¿Qué haríais primero?"}, headers=WRITE)
    assert asked.status_code == 202
    client.app.state.jobs.wait_question(asked.json()[-1]["id"], timeout=10)
    [question] = client.get(url).json()
    assert question["status"] == "answered" and len(question["answers"]) == 3
    wrong = client.post(url, json={"target": "nobody", "text": "¿Hola?"}, headers=WRITE)
    assert wrong.status_code == 422 and wrong.json()["detail"]["message"]


# --- what the reading of the web layer found --------------------------------------------


def test_every_answer_forbids_framing_and_outside_content(client):
    for url in ("/", "/api/workspaces", "/static/css/app.css"):
        headers = client.get(url).headers
        assert headers["x-frame-options"] == "DENY"
        assert "frame-ancestors 'none'" in headers["content-security-policy"]
        assert headers["x-content-type-options"] == "nosniff"
    rejected = client.get("/api/workspaces", headers={"Host": "evil.example"})
    assert rejected.status_code == 400 and rejected.headers["x-frame-options"] == "DENY"


def test_the_api_answers_nothing_to_another_site_not_even_a_read(client):
    for site in ("cross-site", "same-site"):
        response = client.get("/api/workspaces", headers={"Sec-Fetch-Site": site})
        assert response.status_code == 403
    for site in ("same-origin", "none"):
        assert client.get("/api/workspaces", headers={"Sec-Fetch-Site": site}).status_code == 200
    # A tool that says nothing about where it comes from is not a browser on another page.
    assert client.get("/api/workspaces").status_code == 200
    # The page itself can be opened from a link on another site.
    assert client.get("/", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 200


def test_continuing_and_adjourning_answer_that_the_review_is_running(client, sample):
    _, project = sample
    jobs = client.app.state.jobs
    jobs.demo_delay = 0.2
    try:
        review_id = convene(client, project, rounds=3, pause_between_rounds=True).json()["id"]
        run_to_stop(client, review_id)
        url = f"/api/reviews/{review_id}"
        assert client.post(f"{url}/continue", headers=WRITE).json()["is_running"] is True
        run_to_stop(client, review_id)
        assert client.post(f"{url}/adjourn", headers=WRITE).json()["is_running"] is True
    finally:
        jobs.demo_delay = 0
        run_to_stop(client, review_id)


def test_a_review_is_not_deleted_while_a_question_about_it_is_answered(client, sample):
    _, project = sample
    review_id = convene(client, project).json()["id"]
    run_to_stop(client, review_id)
    jobs = client.app.state.jobs
    jobs.demo_delay = 0.3
    try:
        asked = client.post(
            f"/api/reviews/{review_id}/questions",
            json={"target": "secretary", "text": "¿Cuál fue el mayor desacuerdo?"},
            headers=WRITE,
        )
        assert client.delete(f"/api/reviews/{review_id}", headers=WRITE).status_code == 409
    finally:
        jobs.demo_delay = 0
        jobs.wait_question(asked.json()[-1]["id"], timeout=10)
    assert client.delete(f"/api/reviews/{review_id}", headers=WRITE).status_code in (200, 204)


def test_the_room_shows_what_each_speaker_reads_and_their_model(client, sample):
    _, project = sample
    review_id = convene(client, project, speaker_ids=["senior-developer", "end-user", "qa"]).json()["id"]
    speakers = {s["id"]: s for s in run_to_stop(client, review_id)["speakers"]}
    assert speakers["senior-developer"]["reads"] == ["all"]
    assert speakers["end-user"]["reads"] == [] and speakers["end-user"]["model"]


def test_a_running_review_is_stopped_from_the_room_and_resumed(tmp_path, sample):
    from fastapi.testclient import TestClient

    from asamblea.config import Settings
    from asamblea.web.app import create_app

    # A slow demo, so the review is still running when the person presses "stop".
    app = create_app(Settings(data_dir=tmp_path / "slow", demo_delay=0.3))
    with TestClient(app, base_url="http://127.0.0.1:8000") as slow:
        workspace = slow.get("/api/workspaces").json()[0]
        project = slow.get(f"/api/workspaces/{workspace['id']}/projects").json()[0]
        review_id = convene(slow, project, rounds=2).json()["id"]

        view = slow.post(f"/api/reviews/{review_id}/stop", headers=WRITE).json()
        assert view["is_running"] and view["is_stopping"]
        view = run_to_stop(slow, review_id)
        assert (view["status"], view["stop_reason"]) == ("interrupted", "stopped_by_person")
        assert not view["is_stopping"] and view["calls_made"] < 5

        # Stopping one that is not running does nothing; resuming finishes it.
        assert slow.post(f"/api/reviews/{review_id}/stop", headers=WRITE).json()["status"] == "interrupted"
        slow.post(f"/api/reviews/{review_id}/run", headers=WRITE)
        assert run_to_stop(slow, review_id)["status"] == "minutes_draft"
