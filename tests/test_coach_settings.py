from tests.coach_sse import stream_reply
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from rest_framework.test import APIClient

from core.coach import CoachUnavailable, generate_reply
from core.coach_api import run_task
from core.models import CoachTask
from tests.factories import JournalFactory, UserFactory
from users.coach_settings import connection_for, credential_cipher
from users.models import AICoachSettings

URL = "/api/auth/coach-settings/"


@pytest.fixture
def account():
    journal = JournalFactory()
    client = APIClient()
    client.force_authenticate(journal.user)
    return journal, client


@pytest.mark.django_db
def test_settings_require_authentication():
    client = APIClient()
    assert client.get(URL).status_code == 401
    assert client.patch(URL, {"provider": "groq"}, format="json").status_code == 401


@pytest.mark.django_db
def test_encrypted_keys_are_write_only_and_isolated(account):
    journal, client = account
    response = client.patch(URL, {"provider": "groq", "model": "custom/model", "api_key": "secret-groq-key"}, format="json")
    assert response.status_code == 200
    assert response["Cache-Control"] == "no-store"
    assert "secret-groq-key" not in str(response.data)
    stored = AICoachSettings.objects.get(user=journal.user)
    assert "secret-groq-key" not in str(stored.encrypted_keys)
    assert credential_cipher().decrypt(stored.encrypted_keys["groq"].encode()).decode() == "secret-groq-key"
    assert connection_for(journal.user).api_key == "secret-groq-key"
    assert connection_for(journal.user).model == "custom/model"
    assert "secret-groq-key" not in repr(connection_for(journal.user))
    assert "encrypted_keys" not in client.get("/api/auth/me/").data
    other = UserFactory()
    client.force_authenticate(other)
    assert client.get(URL).data["provider"] == "server"
    assert not any(row["has_key"] for row in client.get(URL).data["providers"])
    assert client.patch(URL, {"provider": "gemini", "api_key": "other-secret"}, format="json").status_code == 200
    assert connection_for(journal.user).api_key == "secret-groq-key"


@pytest.mark.django_db
def test_switch_replace_remove_and_server_fallback(account, settings):
    journal, client = account
    settings.COACH_PROVIDER = "openai"
    settings.COACH_MODEL = "server-model"
    settings.COACH_API_KEY = "server-secret"
    assert connection_for(journal.user).api_key == "server-secret"
    for provider, key, model in [("groq", "groq-secret", "custom-groq"), ("gemini", "gemini-secret", "custom-gemini")]:
        assert client.patch(URL, {"provider": provider, "api_key": key, "model": model}, format="json").status_code == 200
    assert client.patch(URL, {"provider": "groq"}, format="json").status_code == 200
    assert connection_for(journal.user).api_key == "groq-secret"
    assert connection_for(journal.user).model == "custom-groq"
    client.patch(URL, {"provider": "groq", "api_key": "replacement", "model": ""}, format="json")
    assert connection_for(journal.user).api_key == "replacement"
    assert connection_for(journal.user).model == "qwen/qwen3.8-27b"
    client.patch(URL, {"provider": "groq", "remove_key": True}, format="json")
    assert connection_for(journal.user).api_key == ""
    with pytest.raises(CoachUnavailable, match="API key"):
        generate_reply(journal, "Prepare my session", {"period": "week"})
    client.patch(URL, {"provider": "server"}, format="json")
    assert connection_for(journal.user).api_key == "server-secret"
    client.patch(URL, {"provider": "gemini"}, format="json")
    assert connection_for(journal.user).api_key == "gemini-secret"


@pytest.mark.django_db
@pytest.mark.parametrize("payload", [
    {"provider": "unknown"}, {"provider": "groq", "api_key": ""},
    {"provider": "groq", "api_key": "key\nheader"},
    {"provider": "groq", "api_key": "key", "remove_key": True},
    {"provider": "server", "api_key": "key"},
    {"provider": "groq", "model": "bad model"},
    {"provider": "groq", "api_key": "x" * 2049},
])
def test_validation_is_atomic(account, payload):
    journal, client = account
    assert client.patch(URL, payload, format="json").status_code == 400
    assert not AICoachSettings.objects.filter(user=journal.user).exists()


@pytest.mark.django_db
def test_chat_and_scheduled_runs_use_personal_credentials(account, settings):
    journal, client = account
    settings.COACH_PROVIDER = "gemini"
    settings.COACH_API_KEY = "server-key"
    client.patch(URL, {"provider": "groq", "model": "custom/groq", "api_key": "personal-key"}, format="json")
    status = client.get(f"/api/journals/{journal.pk}/coach/chat/")
    assert status.data == {"configured": True, "provider": "groq", "model": "custom/groq", "persistent_memory": False}
    task = CoachTask.objects.create(journal=journal, title="Check in", instructions="Prepare my session", configuration={"period": "week"}, frequency="once", start_date="2099-01-01", local_time="09:00", timezone="UTC")
    with patch("core.coach.httpx.Client") as provider:
        provider.return_value.__enter__.return_value.stream.return_value = stream_reply({"content": "Prepare your plan."})
        assert client.post(f"/api/journals/{journal.pk}/coach/chat/", {"instructions": "Prepare my session"}, format="json").status_code == 200
        run = run_task(task.pk)
        assert run.status == "completed"
        assert provider.return_value.__enter__.return_value.stream.call_count == 2
        for call in provider.return_value.__enter__.return_value.stream.call_args_list:
            assert call.args == ("POST", "https://api.groq.com/openai/v1/chat/completions")
            assert call.kwargs["headers"]["Authorization"] == "Bearer personal-key"
            assert call.kwargs["json"]["model"] == "custom/groq"


@pytest.mark.django_db
def test_encryption_rotation_and_unreadable_key(account, settings):
    journal, client = account
    settings.SECRET_KEY = "original-deployment-secret"
    client.patch(URL, {"provider": "groq", "api_key": "personal-key"}, format="json")
    settings.SECRET_KEY = "rotated-secret"
    settings.SECRET_KEY_FALLBACKS = ["original-deployment-secret"]
    assert connection_for(journal.user).api_key == "personal-key"
    settings.SECRET_KEY_FALLBACKS = []
    with pytest.raises(ValueError, match="Save it again"):
        connection_for(journal.user)
    response = client.get(f"/api/journals/{journal.pk}/coach/chat/")
    assert response.status_code == 503
    assert "personal-key" not in str(response.data)
    client.patch(URL, {"provider": "groq", "api_key": "new-key"}, format="json")
    assert connection_for(journal.user).api_key == "new-key"


@pytest.mark.django_db
def test_connection_test_uses_saved_key_and_sends_no_journal_data(account):
    journal, client = account
    client.patch(URL, {"provider": "groq", "model": "test/model", "api_key": "secret-key"}, format="json")
    with patch("httpx.Client") as provider:
        provider.return_value.__enter__.return_value.post.return_value = SimpleNamespace(is_error=False, json=lambda: {"choices": [{"message": {"content": "OK"}}]})
        response = client.post(f"{URL}connection-test/", {"ignored": "never sent"}, format="json")
    assert response.status_code == 200 and response.data["ok"] is True
    call = provider.return_value.__enter__.return_value.post.call_args
    assert call.args[0] == "https://api.groq.com/openai/v1/chat/completions"
    assert call.kwargs["headers"]["Authorization"] == "Bearer secret-key"
    assert call.kwargs["json"] == {"model": "test/model", "messages": [{"role": "user", "content": "Reply OK."}], "max_completion_tokens": 1}
    assert journal.name not in str(call.kwargs["json"]) and "secret-key" not in str(response.data)


@pytest.mark.django_db
def test_connection_test_requires_saved_key_and_sanitizes_provider_error(account):
    _, client = account
    missing = client.post(f"{URL}connection-test/", {}, format="json")
    assert missing.status_code == 400 and missing.data["ok"] is False
    client.patch(URL, {"provider": "groq", "api_key": "keep-secret"}, format="json")
    response = SimpleNamespace(is_error=True, status_code=401, json=lambda: {"error": {"message": "keep-secret invalid"}})
    with patch("httpx.Client") as provider:
        provider.return_value.__enter__.return_value.post.return_value = response
        result = client.post(f"{URL}connection-test/", {}, format="json")
    assert result.status_code == 200 and result.data["ok"] is False
    assert result.data["code"] == "coach_provider_auth" and "keep-secret" not in str(result.data)


@pytest.mark.django_db
def test_connection_test_has_its_own_rate_limit(account):
    _, client = account
    client.patch(URL, {"provider": "groq", "api_key": "test-key"}, format="json")
    with patch("httpx.Client") as provider:
        provider.return_value.__enter__.return_value.post.return_value = SimpleNamespace(is_error=False, json=lambda: {"choices": [{"message": {"content": "OK"}}]})
        for _ in range(10):
            assert client.post(f"{URL}connection-test/", {}, format="json").data["ok"]
        assert client.post(f"{URL}connection-test/", {}, format="json").status_code == 429
        assert provider.return_value.__enter__.return_value.post.call_count == 10
