from asamblea.web.security import hostname_of

WRITE = {"X-Asamblea": "1"}


def test_hostname_of():
    assert hostname_of("localhost:8000") == "localhost"
    assert hostname_of("[::1]:8000") == "::1"
    assert hostname_of("127.0.0.1") == "127.0.0.1"


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["builtin_profiles"] > 0


def test_home_page(client):
    response = client.get("/")
    assert response.status_code == 200 and "Asamblea" in response.text


def test_foreign_host_is_rejected(client):
    assert client.get("/api/health", headers={"Host": "evil.example"}).status_code == 400


def test_writes_need_the_app_header(client):
    assert client.post("/api/profiles/qa/duplicate").status_code == 403
    assert client.post("/api/profiles/qa/duplicate", headers=WRITE).status_code == 201


def test_writes_from_another_origin_are_rejected(client):
    headers = {**WRITE, "Origin": "https://evil.example"}
    assert client.post("/api/profiles/qa/duplicate", headers=headers).status_code == 403


def test_profiles_by_project_and_missing_profile(client):
    assert len(client.get("/api/profiles").json()) > 0
    assert client.get("/api/profiles/nobody").status_code == 404


def test_check_demo_connection(client):
    workspace = client.get("/api/workspaces").json()[0]
    [demo] = client.get(f"/api/workspaces/{workspace['id']}/connections").json()
    result = client.post(f"/api/connections/{demo['id']}/check", headers=WRITE).json()
    assert result["is_demo"] is True
