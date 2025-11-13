import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_chat_message_kitchen_modeling_boston():
    payload = {
        "session_id": "test-session-123",
        "transcript": "I need help with kitchen remodeling in Boston",
        "user_id": "test-user-456"
    }

    response = client.post("/chat/message", json=payload)

    assert response.status_code == 200, f"Unexpected status code: {response.status_code}"
    data = response.json()

    assert "trace_id" in data, "Missing trace_id in response"
    assert "reply_text" in data, "Missing reply_text in response"
    assert "kitchen" in data["reply_text"].lower(), "Response does not mention kitchen"
    assert "boston" in data["reply_text"].lower(), "Response does not mention Boston"