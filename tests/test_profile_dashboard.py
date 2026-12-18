from app.models import User
from app.services.profile_service import profile_completeness
from tests.conftest import login, register


def test_edit_profile_saves_and_cleans_data(client):
    register(client)
    resp = client.post("/profile/edit", data={
        "name": "Asha P", "college": "  ABC College ", "degree": "B.Tech", "branch": "CSE (AI & ML)",
        "current_semester": "5", "graduation_year": "2027",
        "interests": "Machine Learning, Web Development, machine learning, Machine Learning",
    }, follow_redirects=True)
    assert resp.status_code == 200
    user = User.query.one()
    assert user.name == "Asha P"
    assert user.profile.college == "ABC College"
    assert user.profile.current_semester == 5
    # exact duplicates removed
    assert user.profile.interests == "Machine Learning, Web Development, machine learning"
    assert profile_completeness(user.profile) == 100


def test_edit_profile_rejects_bad_semester(client):
    register(client)
    resp = client.post("/profile/edit", data={"name": "Asha", "current_semester": "20"})
    assert resp.status_code == 200
    assert User.query.one().profile.current_semester is None


def test_html_is_escaped(client):
    register(client)
    client.post("/profile/edit", data={"name": "<script>alert(1)</script>", "college": "<b>x</b>"})
    page = client.get("/profile/").data
    assert b"<script>alert(1)</script>" not in page
    assert b"&lt;script&gt;" in page


def test_students_only_see_their_own_data(client):
    register(client, name="Asha", email="asha@example.com")
    client.post("/profile/edit", data={"name": "Asha", "college": "Asha Secret College"})
    client.post("/auth/logout")
    register(client, name="Ravi", email="ravi@example.com")
    for url in ["/dashboard", "/profile/"]:
        assert b"Asha Secret College" not in client.get(url).data


def test_dashboard_shows_completeness_and_empty_states(client):
    register(client)
    page = client.get("/dashboard").data
    assert b"Profile 0% complete" in page
    assert b"No documents yet" in page


def test_security_headers_and_404(client):
    resp = client.get("/no-such-page")
    assert resp.status_code == 404
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
