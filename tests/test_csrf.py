from app import create_app
from app.extensions import db


def test_forms_reject_posts_without_csrf_token():
    app = create_app("testing")
    app.config["WTF_CSRF_ENABLED"] = True
    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.create_all()
        client = app.test_client()
        resp = client.post("/auth/register", data={
            "name": "X Y", "email": "x@example.com", "password": "secret123", "confirm": "secret123"})
        assert resp.status_code == 400
        db.session.remove()
        db.drop_all()
