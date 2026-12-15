import pytest
from rest_framework.test import APIClient
from tests.factories import UserFactory


@pytest.mark.django_db
def test_configuration_survives_a_new_client_and_enforces_ownership():
    user = UserFactory()
    client = APIClient()
    client.force_authenticate(user)
    config = dict(name="Research", journal_type="backtest", currency="EUR",
                  starting_capital="12500.00", display_unit="R",
                  break_even_method="ratio", break_even_value="0.25")
    created = client.post("/api/journals/", config, format="json")
    assert created.status_code == 201
    url = f"/api/journals/{created.data['id']}/"
    second_browser = APIClient()
    second_browser.force_authenticate(user)
    assert all(second_browser.get(url).data[key] == value for key, value in config.items())
    updated = second_browser.patch(url, {"currency": "GBP", "journal_type": "trading"}, format="json")
    assert updated.status_code == 200
    assert client.get(url).data["currency"] == "GBP"
    outsider = APIClient()
    outsider.force_authenticate(UserFactory())
    assert outsider.get(url).status_code == 404
    assert outsider.patch(url, {"currency": "USD"}, format="json").status_code == 404
    assert client.get(url).data["currency"] == "GBP"
