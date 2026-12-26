from rest_framework import serializers

FIELD_IDS = {
    "asset", "side", "entry_datetime", "exit_datetime", "risk_percent", "pnl_r", "status",
    "commission", "swap", "reference_timeframe", "trade_score", "opportunity_timeframe",
    "entry_timeframe", "trend_direction", "session", "setup", "emotions", "mistakes",
    "notes", "trade_notes", "screenshots", "trade-exit-reason",
}
# Notes and screenshots can leave the form too; what trades already hold in them is kept.
REMOVABLE = {"commission", "swap", "reference_timeframe", "trade_score", "opportunity_timeframe",
             "entry_timeframe", "trend_direction", "session", "setup", "emotions", "mistakes",
             "notes", "screenshots", "trade-exit-reason"}
# An optional field shows on the form only once the trader adds it ("shown": true).
OPTIONS = {"label", "visible", "shown"}


def validate_configuration(value):
    if not isinstance(value, dict) or not set(value).issubset(FIELD_IDS):
        raise serializers.ValidationError("Invalid entry fields.")
    for field, options in value.items():
        if not isinstance(options, dict) or not set(options).issubset(OPTIONS):
            raise serializers.ValidationError("Invalid field preferences.")
        if "label" in options and (not isinstance(options["label"], str) or not options["label"].strip() or len(options["label"]) > 60):
            raise serializers.ValidationError("Field names must contain 1–60 characters.")
        for flag in ("visible", "shown"):
            if flag in options and type(options[flag]) is not bool:
                raise serializers.ValidationError("Field visibility must be true or false.")
        if field not in REMOVABLE and options.get("visible") is False:
            raise serializers.ValidationError("Core trade fields cannot be removed.")
    return value


# Field slots the entry form can place: core fields, screenshots, exit reason and custom fields.
ORDER_ID = __import__("re").compile(r"^(?:[a-z][a-z_-]{0,39}|custom-\d{1,12})$")


def validate_order(value):
    if not isinstance(value, list) or len(value) > 200:
        raise serializers.ValidationError("Field order must be a list of up to 200 fields.")
    if any(not isinstance(item, str) or not ORDER_ID.match(item) for item in value):
        raise serializers.ValidationError("Field order contains an unknown field.")
    if len(set(value)) != len(value):
        raise serializers.ValidationError("Each field can appear only once in the order.")
    return value
