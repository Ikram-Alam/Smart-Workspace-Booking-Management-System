from uuid import uuid4

from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app


def test_landing_page():
    with TestClient(app) as client:
        response = client.get("/")
        assert response.status_code == 200
        assert "Book your perfect" in response.text


def test_demo_login_and_register():
    with TestClient(app) as client:
        login = client.post("/login", data={"email": "sara@example.com", "password": "member123"}, follow_redirects=False)
        assert login.status_code == 303
        assert "workspace_token" in login.cookies

        register = client.post("/register", data={"name": "Test Member", "email": f"test.{uuid4().hex}@example.com", "password": "member123"}, follow_redirects=False)
        assert register.status_code == 303
        assert "workspace_token" in register.cookies
