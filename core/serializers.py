import math
from decimal import Decimal

from rest_framework import serializers

from . import custom_field_types, field_options
from .models import Asset, EmotionTag, Journal, MistakeTag, SetupTag, Trade, TradeScreenshot, TradeCustomField

_UNSET = object()


class JournalSerializer(serializers.ModelSerializer):
    class Meta:
        model = Journal
        fields = (
            "id",
            "name",
            "journal_type",
            "is_archived",
            "starting_capital",
            "currency",
            "display_unit",
            "entry_risk_unit",
            "entry_pnl_unit",
            "rating_style",
            "break_even_method",
            "break_even_value",
            "risk_capital",
            "current_balance",
            "deleted_fields",
            "synthetic_data_enabled",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "current_balance",
            "deleted_fields",
            "synthetic_data_enabled",
            "created_at",
            "updated_at",
        )

    current_balance = serializers.SerializerMethodField()

    def get_current_balance(self, journal):
        """Starting capital plus every realized money PnL: the capital a new trade is measured
        against when the journal's risk follows the balance."""
        from .services import journal_balance
        return str(journal_balance(journal)) if journal.pk else None

    def validate(self, attrs):
        # Percent units are measured against a capital; money and R can be entered without one.
        capital = attrs.get("starting_capital", getattr(self.instance, "starting_capital", 0)) or 0
        if capital <= 0:
            errors = {}
            if attrs.get("entry_pnl_unit") == "PCT":
                errors["entry_pnl_unit"] = "Set a starting capital before entering results in percent."
            if attrs.get("break_even_method") == "percent":
                errors["break_even_method"] = "Set a starting capital before using a break-even threshold in percent."
            if attrs.get("risk_capital") == "balance":
                errors["risk_capital"] = "Set a starting capital before measuring risk against the balance."
            if errors:
                raise serializers.ValidationError(errors)
        return attrs


class AssetSerializer(serializers.ModelSerializer):
    class Meta:
        model = Asset
        fields = ("id", "symbol", "name", "is_archived")
        read_only_fields = ("id", "is_archived")


class EmotionTagSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmotionTag
        fields = ("id", "label", "is_archived")
        read_only_fields = ("id", "is_archived")


class MistakeTagSerializer(serializers.ModelSerializer):
    class Meta:
        model = MistakeTag
        fields = ("id", "label", "is_archived")
        read_only_fields = ("id", "is_archived")


class SetupTagSerializer(serializers.ModelSerializer):
    class Meta:
        model = SetupTag
        fields = ("id", "label", "is_archived")
        read_only_fields = ("id", "is_archived")


class TradeScreenshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = TradeScreenshot
        fields = ("id", "image_url", "section", "display_width", "uploaded_at")
        read_only_fields = ("id", "image_url", "uploaded_at")


class _AssetBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Asset
        fields = ("id", "symbol")


class _SetupTagBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = SetupTag
        fields = ("id", "label")


class _EmotionTagBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmotionTag
        fields = ("id", "label")


class _MistakeTagBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = MistakeTag
        fields = ("id", "label")


class TradeCustomFieldSerializer(serializers.ModelSerializer):
    class Meta:
        model = TradeCustomField
        fields = ("id", "section", "label", "field_type", "options", "config", "role", "created_at")
        read_only_fields = ("id", "created_at")

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["options"] = field_options.normalize(instance.options)
        data["config"] = {**custom_field_types.default_config(instance.field_type), **(instance.config or {})}
        return data

    def validate(self, attrs):
        label = attrs.get("label", "").strip()
        if not label:
            raise serializers.ValidationError({"label": "Enter a field name."})
        journal = self.context["journal"]
        if TradeCustomField.objects.filter(journal=journal, section=attrs["section"], label__iexact=label).exists():
            raise serializers.ValidationError({"label": "A field with this name already exists in this section."})
        try:
            options = field_options.build_new(attrs.get("options", []))
        except field_options.OptionError as error:
            raise serializers.ValidationError({"options": str(error)})
        field_type = attrs.get("field_type", "text")
        if field_type == "select" and not options:
            raise serializers.ValidationError({"options": "Add at least one dropdown option."})
        if field_type not in custom_field_types.OPTION_TYPES and options:
            raise serializers.ValidationError({"options": "Options are only supported for dropdown and multi-select fields."})
        try:
            attrs["config"] = custom_field_types.clean_config(field_type, attrs.get("config"))
            if field_type == "formula" and not attrs["config"].get("expression"):
                raise custom_field_types.ConfigError("Write the formula.")
        except custom_field_types.ConfigError as error:
            raise serializers.ValidationError({"config": str(error)})
        role = attrs.get("role")
        if role:
            # Built-in roles all drive a dropdown, and each exists at most once per journal.
            if attrs.get("field_type", "text") != "select":
                raise serializers.ValidationError({"role": "This role needs a dropdown field."})
            if TradeCustomField.objects.filter(journal=journal, role=role).exists():
                raise serializers.ValidationError({"role": "This journal already has a field with this role."})
        attrs["label"], attrs["options"] = label, options
        return attrs


class TradeSerializer(serializers.ModelSerializer):
    def validate_notes_document(self, value):
        from .note_documents import validate_notes_document
        return validate_notes_document(value)

    trade_score = serializers.DecimalField(max_digits=4, decimal_places=2, min_value=0, max_value=10, allow_null=True, required=False, coerce_to_string=False)
    effective_status = serializers.SerializerMethodField()
    # Read-only nested output
    asset = _AssetBriefSerializer(read_only=True)
    setup = _SetupTagBriefSerializer(read_only=True)
    emotions = _EmotionTagBriefSerializer(many=True, read_only=True)
    mistakes = _MistakeTagBriefSerializer(many=True, read_only=True)
    screenshots = TradeScreenshotSerializer(many=True, read_only=True)

    # Write-only ID input
    asset_id = serializers.PrimaryKeyRelatedField(
        queryset=Asset.objects.none(), write_only=True, required=False, allow_null=True
    )
    asset_symbol = serializers.CharField(write_only=True, required=False)
    setup_id = serializers.PrimaryKeyRelatedField(
        queryset=SetupTag.objects.none(), write_only=True, required=False, allow_null=True
    )
    emotion_ids = serializers.PrimaryKeyRelatedField(
        queryset=EmotionTag.objects.none(), many=True, write_only=True
    )
    mistake_ids = serializers.PrimaryKeyRelatedField(
        queryset=MistakeTag.objects.none(), many=True, write_only=True, required=False
    )

    class Meta:
        model = Trade
        fields = (
            "id",
            "asset",
            "asset_id",
            "asset_symbol",
            "side",
            "entry_datetime",
            "exit_datetime",
            "risk_percent",
            "capital_basis",
            "risk_amount",
            "pnl_amount",
            "pnl_r",
            "risk_input",
            "pnl_input",
            "commission",
            "swap",
            "reference_timeframe",
            "trade_score",
            "opportunity_timeframe",
            "entry_timeframe",
            "trend_direction",
            "setup",
            "setup_id",
            "session",
            "emotions",
            "emotion_ids",
            "mistakes",
            "mistake_ids",
            "status",
            "notes",
            "notes_document",
            "custom_fields",
            "effective_status",
            "screenshots",
            "created_at",
            "updated_at",
        )
        # status is kept for older trades but no longer set by hand: effective_status follows the PnL.
        # risk_amount and pnl_amount can be sent instead of risk_percent and pnl_r: whichever of a pair is sent
        # is kept as given and the other is worked out (risk_input and pnl_input say which was given).
        read_only_fields = ("id", "created_at", "updated_at", "capital_basis", "risk_input", "pnl_input", "status")
        extra_kwargs = {
            "risk_amount": {"min_value": Decimal("0.000001")},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        journal = self.context.get("journal")
        if journal:
            self.fields["asset_id"].queryset = Asset.objects.filter(journal=journal)
            self.fields["setup_id"].queryset = SetupTag.objects.filter(journal=journal)
            self.fields["emotion_ids"].child_relation.queryset = EmotionTag.objects.filter(journal=journal)
            self.fields["mistake_ids"].child_relation.queryset = MistakeTag.objects.filter(journal=journal)
            if "emotions" in (journal.deleted_fields or ()):
                self.fields["emotion_ids"].required = False

    def to_internal_value(self, data):
        # A field the trader deleted takes no values again, from a stale draft or an old form.
        journal = self.context.get("journal")
        if journal and journal.deleted_fields and hasattr(data, "copy"):
            from .field_deletion import drop_deleted
            data = drop_deleted(journal, data.copy())
        return super().to_internal_value(data)

    def get_effective_status(self, trade):
        from .services import effective_trade_status
        return effective_trade_status(trade, self.context.get("journal"))

    def validate_custom_fields(self, values):
        if not isinstance(values, dict):
            raise serializers.ValidationError("Custom fields must be an object.")
        if not values:
            return values
        journal = self.context.get("journal") or getattr(self.instance, "journal", None)
        definitions = {str(field.id): field for field in TradeCustomField.objects.filter(journal=journal)}
        errors = {}
        resolved = {}
        for key, value in values.items():
            definition = definitions.get(key)
            if definition is None:
                errors[key] = "This field does not belong to this journal."
                continue
            if value is None or value == "" or value == []:
                continue
            current = (self.instance.custom_fields or {}).get(key) if self.instance is not None else None
            valid, stored = custom_field_types.clean_value(definition, value, current)
            if valid and stored != value:
                resolved[key] = stored
            if not valid:
                errors[key] = f"Enter a valid value for {definition.label}."
        if errors:
            raise serializers.ValidationError(errors)
        return {**values, **resolved}

    def validate(self, attrs):
        exit_dt = attrs.get("exit_datetime", getattr(self.instance, "exit_datetime", None))
        entry_dt = attrs.get("entry_datetime", getattr(self.instance, "entry_datetime", None))
        if exit_dt and entry_dt and exit_dt <= entry_dt:
            raise serializers.ValidationError(
                {"exit_datetime": "Exit datetime must be after entry datetime."}
            )
        self._resolve_money_inputs(attrs)
        if not self.instance and not attrs.get("asset_id") and not attrs.get("asset_symbol"):
            raise serializers.ValidationError(
                {"asset_id": "Provide either asset_id or asset_symbol."}
            )
        return attrs

    # (pair input, value sent as typed, value sent as money, input name for each)
    MONEY_PAIRS = (("risk_input", "risk_percent", "risk_amount", "PERCENT"), ("pnl_input", "pnl_r", "pnl_amount", "R"))

    def _resolve_money_inputs(self, attrs):
        """Record which value of each pair was sent. When both are sent (a client echoing a whole
        trade back), the trade keeps the input it already had."""
        sent = getattr(self, "initial_data", {}) or {}
        for input_name, unit_field, amount_field, unit_input in self.MONEY_PAIRS:
            if amount_field in sent and unit_field not in sent:
                attrs[input_name] = "AMOUNT"
            elif unit_field in sent and amount_field not in sent:
                attrs[input_name] = unit_input
            elif amount_field in sent and unit_field in sent:
                current = getattr(self.instance, input_name, unit_input)
                attrs.pop(unit_field if current == "AMOUNT" else amount_field, None)
        if attrs.get("risk_input", getattr(self.instance, "risk_input", "PERCENT")) == "AMOUNT":
            amount = attrs.get("risk_amount")
            journal = self.context.get("journal")
            capital = self.instance.capital_basis if self.instance else (journal.starting_capital if journal else None)
            if amount is not None and capital and capital > 0 and amount / capital * 100 >= 1000:
                raise serializers.ValidationError({"risk_amount": "Risk cannot be ten times the starting capital or more."})

    def _resolve_asset(self, asset_id, asset_symbol, journal):
        if asset_id is not None:
            return asset_id
        if asset_symbol:
            symbol = asset_symbol.strip().upper()
            asset, _ = Asset.objects.get_or_create(
                journal=journal, symbol=symbol, defaults={"name": symbol}
            )
            return asset
        return None

    def create(self, validated_data):
        asset_id = validated_data.pop("asset_id", None)
        asset_symbol = validated_data.pop("asset_symbol", None)
        setup = validated_data.pop("setup_id", None)
        emotions = validated_data.pop("emotion_ids", [])
        mistakes = validated_data.pop("mistake_ids", [])
        journal = validated_data.get("journal")
        asset = self._resolve_asset(asset_id, asset_symbol, journal)
        trade = Trade.objects.create(asset=asset, setup=setup, **validated_data)
        trade.emotions.set(emotions)
        trade.mistakes.set(mistakes)
        return trade

    def update(self, instance, validated_data):
        asset_id = validated_data.pop("asset_id", None)
        asset_symbol = validated_data.pop("asset_symbol", None)
        setup = validated_data.pop("setup_id", _UNSET)
        emotions = validated_data.pop("emotion_ids", None)
        mistakes = validated_data.pop("mistake_ids", None)

        asset = self._resolve_asset(asset_id, asset_symbol, instance.journal)
        if asset is not None:
            instance.asset = asset
        if setup is not _UNSET:
            instance.setup = setup
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if emotions is not None:
            instance.emotions.set(emotions)
        if mistakes is not None:
            instance.mistakes.set(mistakes)
        return instance


class AnalyticsTradeSerializer(TradeSerializer):
    """Keep history reads small; fetch notes and attachments on opening a trade."""
    analytics_only = serializers.BooleanField(default=True, read_only=True)

    class Meta(TradeSerializer.Meta):
        fields = tuple(field for field in TradeSerializer.Meta.fields
                       if field not in {"notes", "notes_document", "screenshots"}) + ("analytics_only",)

    def _analytic_keys(self):
        # Breakdown reads number, choice, checkbox, rating and date fields; text stays out of history reads.
        if "_analytic_keys" not in self.context:
            journal = self.context.get("journal")
            self.context["_analytic_keys"] = {
                str(pk) for pk in TradeCustomField.objects.filter(journal=journal, field_type__in=custom_field_types.ANALYTIC_TYPES).values_list("pk", flat=True)
            } if journal else set()
        return self.context["_analytic_keys"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        keys = self._analytic_keys()
        data["custom_fields"] = {key: value for key, value in (data.get("custom_fields") or {}).items() if key in keys}
        return data
