from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_blank_question_is_rejected():
    for body in ({"question": ""}, {"question": "   "}, {}):
        assert client.post("/ask", json=body).status_code == 422
