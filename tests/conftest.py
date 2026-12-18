import pytest

from app import create_app
from app.extensions import db


@pytest.fixture()
def app(tmp_path):
    app = create_app("testing")
    app.config["UPLOAD_FOLDER"] = str(tmp_path / "uploads")
    app.config["EMBEDDINGS_FOLDER"] = str(tmp_path / "embeddings")
    with app.app_context():
        db.drop_all()
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def register(client, name="Asha Patil", email="asha@example.com", password="secret123"):
    return client.post("/auth/register", data={
        "name": name, "email": email, "password": password, "confirm": password,
    }, follow_redirects=True)


def login(client, email="asha@example.com", password="secret123", next_url=None):
    url = "/auth/login" + (f"?next={next_url}" if next_url else "")
    return client.post(url, data={"email": email, "password": password})
