"""Fixed field roles (renames never disconnect built-in features) and per-journal entry defaults."""
from decimal import Decimal

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from rest_framework.test import APIClient

from core.models import Journal, TradeCustomField
from tests.factories import JournalFactory, UserFactory


@pytest.fixture
def journal():
    return JournalFactory()


@pytest.fixture
def client(journal):
    api = APIClient()
    api.force_authenticate(journal.user)
    return api


def fields_url(journal):
    return f"/api/journals/{journal.pk}/custom-fields/"


@pytest.mark.django_db
def test_role_is_created_returned_and_survives_a_rename(client, journal):
    created = client.post(fields_url(journal), {"section": "execution", "label": "Sell labels", "field_type": "select", "options": ["Short"], "role": "side_sell"}, format="json")
    assert created.status_code == 201 and created.data["role"] == "side_sell"
    renamed = client.patch(f"{fields_url(journal)}{created.data['id']}/", {"label": "Short labels"}, format="json")
    assert renamed.status_code == 200
    assert renamed.data["label"] == "Short labels" and renamed.data["role"] == "side_sell"
    listed = client.get(fields_url(journal)).data
    assert [field["role"] for field in listed] == ["side_sell"]
    # Exit reason was removed from the product (2026-12-26): no new exit reason field.
    refused = client.post(fields_url(journal), {"section": "performance", "label": "Exit reason", "field_type": "select", "options": ["Target"], "role": "exit_reason"}, format="json")
    assert refused.status_code == 400 and "role" in refused.data


@pytest.mark.django_db
def test_role_is_unique_per_journal_needs_a_dropdown_and_cannot_be_patched(client, journal):
    base = {"section": "execution", "field_type": "select", "options": ["Long"], "role": "side_buy"}
    assert client.post(fields_url(journal), {**base, "label": "BUY side labels"}, format="json").status_code == 201
    duplicate = client.post(fields_url(journal), {**base, "label": "Long labels"}, format="json")
    assert duplicate.status_code == 400 and "role" in duplicate.data
    text = client.post(fields_url(journal), {"section": "execution", "label": "Note", "field_type": "text", "role": "exit_reason"}, format="json")
    assert text.status_code == 400 and "role" in text.data
    unknown = client.post(fields_url(journal), {"section": "execution", "label": "Odd", "field_type": "select", "options": ["A"], "role": "anything"}, format="json")
    assert unknown.status_code == 400
    field = TradeCustomField.objects.get(journal=journal, role="side_buy")
    assert client.patch(f"{fields_url(journal)}{field.pk}/", {"role": None}, format="json").status_code == 400
    other = JournalFactory(user=journal.user)
    assert client.post(fields_url(other), {**base, "label": "BUY side labels"}, format="json").status_code == 201


@pytest.mark.django_db
def test_side_label_fields_cannot_be_deleted_but_exit_reason_can(client, journal):
    side = TradeCustomField.objects.create(journal=journal, section="execution", label="SELL side labels", field_type="select", options=["Short"], role="side_sell")
    exit_reason = TradeCustomField.objects.create(journal=journal, section="performance", label="Exit reason", field_type="select", options=["Stop"], role="exit_reason")
    assert client.delete(f"{fields_url(journal)}{side.pk}/").status_code == 400
    assert TradeCustomField.objects.filter(pk=side.pk).exists()
    assert client.delete(f"{fields_url(journal)}{exit_reason.pk}/").status_code == 204


@pytest.mark.django_db
def test_entry_defaults_round_trip_and_percent_units_need_capital(client, journal):
    url = f"/api/journals/{journal.pk}/"
    data = client.get(url).data
    assert (data["entry_risk_unit"], data["entry_pnl_unit"], data["rating_style"]) == ("PCT", "R", "score")
    updated = client.patch(url, {"entry_risk_unit": "USD", "entry_pnl_unit": "PCT", "rating_style": "stars"}, format="json")
    assert updated.status_code == 200
    assert (updated.data["entry_risk_unit"], updated.data["entry_pnl_unit"], updated.data["rating_style"]) == ("USD", "PCT", "stars")
    empty = JournalFactory(user=journal.user, starting_capital=Decimal("0"))
    # Money can be entered without a capital (product decision, 2026-12-25); percent results cannot.
    assert client.patch(f"/api/journals/{empty.pk}/", {"entry_risk_unit": "USD", "entry_pnl_unit": "USD"}, format="json").status_code == 200
    refused = client.patch(f"/api/journals/{empty.pk}/", {"entry_pnl_unit": "PCT", "break_even_method": "percent", "risk_capital": "balance"}, format="json")
    assert refused.status_code == 400 and {"entry_pnl_unit", "break_even_method", "risk_capital"} <= set(refused.data)
    assert client.patch(f"/api/journals/{empty.pk}/", {"rating_style": "stars", "entry_pnl_unit": "R"}, format="json").status_code == 200


@pytest.mark.django_db
def test_field_order_is_saved_per_journal_and_validated(client, journal):
    order = ["asset", "side", "pnl_r", "custom-12", "trade-exit-reason", "screenshots"]
    saved = client.patch("/api/auth/me/", {"entry_order_update": {"journal_id": journal.pk, "order": order}}, format="json")
    assert saved.status_code == 200
    assert saved.data["entry_configuration"]["orders"][str(journal.pk)] == order
    for bad in [["asset", "asset"], ["DROP TABLE"], "asset", ["x" * 80]]:
        assert client.patch("/api/auth/me/", {"entry_order_update": {"journal_id": journal.pk, "order": bad}}, format="json").status_code == 400
    outsider = JournalFactory(user=UserFactory())
    assert client.patch("/api/auth/me/", {"entry_order_update": {"journal_id": outsider.pk, "order": order}}, format="json").status_code == 400
    layout = {"scope": "future", "journal_id": journal.pk, "fields": {"trade_score": {"label": "Grade"}}}
    future = client.patch("/api/auth/me/", {"entry_configuration_update": layout}, format="json")
    assert future.status_code == 200
    assert future.data["entry_configuration"]["default_order"] == order
    assert future.data["entry_configuration"]["orders"][str(journal.pk)] == order


@pytest.mark.django_db(transaction=True)
def test_migrations_assign_roles_by_old_labels_and_copy_rating_style():
    user = UserFactory()
    user.rating_style = "stars"
    user.save(update_fields=["rating_style"])
    journal = JournalFactory(user=user)
    first = TradeCustomField.objects.create(journal=journal, section="performance", label=" Exit Reason ", field_type="select", options=["Stop"])
    second = TradeCustomField.objects.create(journal=journal, section="notes", label="exit reason", field_type="select", options=["Stop"])
    buy = TradeCustomField.objects.create(journal=journal, section="execution", label="BUY side labels", field_type="select", options=["Long"])
    text = TradeCustomField.objects.create(journal=journal, section="execution", label="Sell side labels", field_type="text")
    executor = MigrationExecutor(connection)
    try:
        executor.migrate([("core", "0018_journal_is_archived")])
        MigrationExecutor(connection).migrate([("core", "0020_journal_entry_defaults")])
        roles = dict(TradeCustomField.objects.values_list("pk", "role"))
        assert roles[first.pk] == "exit_reason" and roles[second.pk] is None
        assert roles[buy.pk] == "side_buy" and roles[text.pk] is None
        # Read only this column: journal columns added after 0020 do not exist at this migration.
        assert Journal.objects.filter(pk=journal.pk).values_list("rating_style", flat=True).get() == "stars"
        assert TradeCustomField.objects.filter(pk=first.pk).values_list("label", flat=True).get() == " Exit Reason "
    finally:
        MigrationExecutor(connection).migrate([("core", "0028_journal_deleted_fields")])
