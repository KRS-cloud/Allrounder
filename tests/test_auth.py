from app.models import User
from tests.conftest import login, register


def test_register_creates_user_with_hashed_password_and_profile(client, app):
    resp = register(client)
    assert resp.status_code == 200
    user = User.query.filter_by(email="asha@example.com").one()
    assert user.password_hash != "secret123"
    assert user.check_password("secret123")
    assert user.role == "student"
    assert user.profile is not None


def test_register_rejects_duplicate_email_case_insensitive(client):
    register(client)
    client.post("/auth/logout")
    resp = register(client, email="ASHA@example.com")
    assert b"already exists" in resp.data
    assert User.query.count() == 1


def test_register_rejects_weak_password(client):
    resp = register(client, password="abcdefgh")
    assert b"letter and one number" in resp.data
    assert User.query.count() == 0


def test_login_wrong_password_shows_generic_error(client):
    register(client)
    client.post("/auth/logout")
    resp = login(client, password="wrongpass1")
    assert resp.status_code == 200
    assert b"Invalid email or password" in resp.data


def test_login_and_logout(client):
    register(client)
    client.post("/auth/logout")
    resp = login(client)
    assert resp.status_code == 302 and resp.location.endswith("/dashboard")
    client.post("/auth/logout")
    assert client.get("/dashboard").status_code == 302


def test_logout_requires_post(client):
    register(client)
    assert client.get("/auth/logout").status_code == 405


def test_login_blocks_open_redirect(client):
    register(client)
    client.post("/auth/logout")
    resp = login(client, next_url="https://evil.example.com/")
    assert resp.location.endswith("/dashboard")
    client.post("/auth/logout")
    resp = login(client, next_url="//evil.example.com/")
    assert resp.location.endswith("/dashboard")
    client.post("/auth/logout")
    resp = login(client, next_url="/profile/")
    assert resp.location.endswith("/profile/")


def test_protected_pages_need_login(client):
    for url in ["/dashboard", "/profile/", "/profile/edit", "/documind/", "/edupredict/", "/careermap/"]:
        resp = client.get(url)
        assert resp.status_code == 302 and "/auth/login" in resp.location, url
