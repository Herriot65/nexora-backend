from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.db.models.functions import Lower


class Journal(models.Model):
    JOURNAL_TYPE_CHOICES = [("trading", "Trading"), ("backtest", "Backtest")]
    BREAK_EVEN_METHOD_CHOICES = [("ratio", "Ratio"), ("profit", "Profit"), ("percent", "% of capital")]
    RISK_CAPITAL_CHOICES = [("starting", "Starting capital"), ("balance", "Current balance")]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="journals")
    name = models.CharField(max_length=255)
    journal_type = models.CharField(max_length=20, choices=JOURNAL_TYPE_CHOICES, default="trading")
    starting_capital = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal("0"))
    currency = models.CharField(max_length=10, default="USD")
    display_unit = models.CharField(max_length=3, choices=[("R", "R"), ("USD", "$"), ("PCT", "%")], default="R")
    # How a new trade is entered in this journal; each entry can still switch per field.
    entry_risk_unit = models.CharField(max_length=3, choices=[("PCT", "%"), ("USD", "$")], default="PCT")
    entry_pnl_unit = models.CharField(max_length=3, choices=[("R", "R"), ("USD", "$"), ("PCT", "%")], default="R")
    rating_style = models.CharField(max_length=10, choices=[("score", "Score"), ("stars", "Stars")], default="score")
    break_even_method = models.CharField(max_length=10, choices=BREAK_EVEN_METHOD_CHOICES, default="ratio")
    break_even_value = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    # The capital a trade's risk % and % PnL are measured against: the starting capital, or the balance
    # when the trade was entered (starting capital plus the money PnL of trades realized before it).
    risk_capital = models.CharField(max_length=10, choices=RISK_CAPITAL_CHOICES, default="starting")
    # Optional built-in trade fields the trader deleted, values included; see core.field_deletion.
    deleted_fields = models.JSONField(default=list, blank=True)
    is_archived = models.BooleanField(default=False, db_index=True)
    synthetic_data_enabled = models.BooleanField(default=False)
    synthetic_catalog_ids = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["user", "name"], name="unique_journal_name_per_user"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.user.email})"


class Asset(models.Model):
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name="assets")
    symbol = models.CharField(max_length=50)
    name = models.CharField(max_length=100, blank=True)
    is_archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["symbol"]
        constraints = [
            models.UniqueConstraint(fields=["journal", "symbol"], name="unique_asset_symbol_per_journal"),
        ]

    def save(self, *args, **kwargs):
        self.symbol = self.symbol.upper()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.symbol


class EmotionTag(models.Model):
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name="emotion_tags")
    label = models.CharField(max_length=50)
    is_archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["label"]

    def __str__(self) -> str:
        return self.label


class MistakeTag(models.Model):
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name="mistake_tags")
    label = models.CharField(max_length=50)
    is_archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["label"]

    def __str__(self) -> str:
        return self.label


class SetupTag(models.Model):
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name="setup_tags")
    label = models.CharField(max_length=100)
    is_archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["label"]

    def __str__(self) -> str:
        return self.label


class TradeCustomField(models.Model):
    SECTION_CHOICES = [(key, label) for key, label in [
        ("execution", "Execution"), ("performance", "Performance"), ("setup", "Setup"),
        ("psychology", "Psychology"), ("notes", "Notes"), ("trade_notes", "Trade notes"),
    ]]
    TYPE_CHOICES = [
        ("text", "Text"), ("number", "Number"), ("select", "Dropdown"), ("boolean", "Checkbox"),
        ("multiselect", "Multi-select"), ("date", "Date"), ("rating", "Rating"),
        ("url", "Link"), ("longtext", "Long text"), ("files", "Images"), ("formula", "Formula"),
    ]
    # A role ties a field to a built-in feature, so the trader can rename it freely.
    ROLE_CHOICES = [("exit_reason", "Exit reason"), ("side_buy", "Buy side labels"), ("side_sell", "Sell side labels")]
    PROTECTED_ROLES = {"side_buy", "side_sell"}
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name="trade_custom_fields")
    section = models.CharField(max_length=20, choices=SECTION_CHOICES)
    label = models.CharField(max_length=80)
    field_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default="text")
    options = models.JSONField(default=list, blank=True)
    # Type settings, such as a number's format or a rating's style; see core.custom_field_types.
    config = models.JSONField(default=dict, blank=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(Lower("label"), "journal", "section", name="unique_trade_field_label_in_section"),
            models.UniqueConstraint(fields=["journal", "role"], condition=models.Q(role__isnull=False), name="unique_trade_field_role_per_journal"),
        ]

    def __str__(self):
        return f"{self.section}: {self.label}"


class JournalOption(models.Model):
    """A choice in a journal's trend, session or timeframe list.

    Trades keep storing ``value``, which never changes; the trader sees ``label``, which can be
    renamed, so a rename never splits history. Removing a choice archives it.
    """
    KIND_CHOICES = [("timeframe", "Timeframe"), ("trend", "Trend"), ("session", "Session")]
    MAX_LENGTH = {"timeframe": 10, "trend": 20, "session": 50}
    TRADE_FIELDS = {
        "timeframe": ("reference_timeframe", "opportunity_timeframe", "entry_timeframe"),
        "trend": ("trend_direction",),
        "session": ("session",),
    }
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name="list_options")
    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    value = models.CharField(max_length=50)
    label = models.CharField(max_length=50)
    position = models.PositiveIntegerField(default=0)
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["kind", "position", "id"]
        constraints = [
            models.UniqueConstraint(Lower("value"), "journal", "kind", name="unique_journal_option_value"),
        ]

    def __str__(self):
        return f"{self.kind}: {self.label}"


class Trade(models.Model):
    class TrendDirection(models.TextChoices):
        BULLISH = "BULLISH", "Bullish"
        BEARISH = "BEARISH", "Bearish"
        RANGE = "RANGE", "Range"

    class Side(models.TextChoices):
        BUY = "BUY", "Buy"
        SELL = "SELL", "Sell"

    class Status(models.TextChoices):
        WIN = "WIN", "Win"
        LOSS = "LOSS", "Loss"
        BE = "BE", "Break Even"

    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name="trades")
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="trades")
    side = models.CharField(max_length=10, choices=Side.choices)
    entry_datetime = models.DateTimeField()
    exit_datetime = models.DateTimeField(null=True, blank=True)
    risk_percent = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    capital_basis = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    risk_amount = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    pnl_amount = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    pnl_r = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)
    # Which value of each pair was given (typed, or sent by an integration); the other is worked out
    # from it when the risk or the capital is known, and left empty otherwise.
    risk_input = models.CharField(max_length=7, choices=[("PERCENT", "%"), ("AMOUNT", "Amount")], default="PERCENT")
    pnl_input = models.CharField(max_length=6, choices=[("R", "R"), ("AMOUNT", "Amount")], default="R")
    commission = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    swap = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    reference_timeframe = models.CharField(max_length=10, null=True, blank=True)
    trade_score = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(10)])
    opportunity_timeframe = models.CharField(max_length=10, null=True, blank=True)
    entry_timeframe = models.CharField(max_length=10, null=True, blank=True)
    trend_direction = models.CharField(max_length=20, null=True, blank=True)
    setup = models.ForeignKey(SetupTag, on_delete=models.PROTECT, null=True, blank=True, related_name="trades")
    session = models.CharField(max_length=50, null=True, blank=True)

    emotions = models.ManyToManyField(EmotionTag, through="TradeEmotion")
    mistakes = models.ManyToManyField(MistakeTag, through="TradeMistake", blank=True)

    # null = auto-derive (pnl_r > 0 → WIN, < 0 → LOSS, == 0 → BE, no pnl_r and no exit → OPEN)
    status = models.CharField(max_length=10, choices=Status.choices, null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    notes_document = models.JSONField(default=dict, blank=True)
    is_synthetic = models.BooleanField(default=False, db_index=True)
    custom_fields = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if self._state.adding:
            self.capital_basis = self.journal.starting_capital if self.journal.starting_capital > 0 else None
        step = Decimal("0.000001")
        if self.risk_input == "AMOUNT":
            amount = self.risk_amount
            self.risk_percent = (amount / self.capital_basis * 100).quantize(step) if amount is not None and self.capital_basis else None
        elif self.capital_basis and self.risk_percent is not None:
            self.risk_amount = (self.capital_basis * Decimal(str(self.risk_percent)) / 100).quantize(step)
        else:
            self.risk_amount = None
        if self.pnl_input == "AMOUNT":
            amount = self.pnl_amount
            self.pnl_r = (amount / self.risk_amount).quantize(step) if amount is not None and self.risk_amount else None
        elif self.risk_amount and self.pnl_r is not None:
            self.pnl_amount = (self.risk_amount * Decimal(str(self.pnl_r))).quantize(step)
        elif self.pnl_r is None and not self._state.adding:
            self.pnl_amount = None
        money_fields = {"capital_basis", "risk_percent", "risk_amount", "pnl_r", "pnl_amount", "risk_input", "pnl_input"}
        if kwargs.get("update_fields") and money_fields.intersection(kwargs["update_fields"]):
            kwargs["update_fields"] = set(kwargs["update_fields"]) | money_fields
        super().save(*args, **kwargs)

    def clean(self) -> None:
        errors = {}
        if self.exit_datetime and self.entry_datetime and self.exit_datetime <= self.entry_datetime:
            errors["exit_datetime"] = "Exit datetime must be after entry datetime."
        if errors:
            raise ValidationError(errors)

    class Meta:
        ordering = ["-entry_datetime", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(trade_score__isnull=True) | (models.Q(trade_score__gte=0) & models.Q(trade_score__lte=10)),
                name="trade_score_between_0_and_10",
            ),
        ]
        indexes = [
            models.Index(fields=["journal", "entry_datetime"]),
            models.Index(fields=["journal", "status"]),
            models.Index(fields=["journal", "asset"]),
        ]

    def __str__(self) -> str:
        return f"{self.asset.symbol} {self.side} {self.entry_datetime:%Y-%m-%d}"


class TradeEmotion(models.Model):
    trade = models.ForeignKey(Trade, on_delete=models.CASCADE)
    emotion = models.ForeignKey(EmotionTag, on_delete=models.CASCADE)

    class Meta:
        unique_together = [("trade", "emotion")]


class TradeMistake(models.Model):
    trade = models.ForeignKey(Trade, on_delete=models.CASCADE)
    mistake = models.ForeignKey(MistakeTag, on_delete=models.CASCADE)

    class Meta:
        unique_together = [("trade", "mistake")]


class TradeScreenshot(models.Model):
    client_id = models.CharField(max_length=100, null=True, blank=True)
    trade = models.ForeignKey(Trade, on_delete=models.CASCADE, related_name="screenshots")
    image_url = models.URLField(max_length=2000)
    section = models.CharField(max_length=100, null=True, blank=True)
    display_width = models.PositiveSmallIntegerField(default=100, validators=[MinValueValidator(25), MaxValueValidator(100)])
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]
        constraints = [models.UniqueConstraint(fields=["trade", "client_id"], name="unique_trade_screenshot_client_id")]

    def __str__(self) -> str:
        return f"Screenshot for trade {self.trade_id}"


class ImportBatch(models.Model):
    SOURCE_MT5_HTML = "mt5_html"
    SOURCE_CHOICES = [(SOURCE_MT5_HTML, "MT5 HTML Report")]

    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name="import_batches")
    source = models.CharField(max_length=50, choices=SOURCE_CHOICES)
    filename = models.CharField(max_length=255, blank=True)
    format_detected = models.CharField(max_length=20, blank=True)
    imported_at = models.DateTimeField(auto_now_add=True)
    raw_rows_found = models.IntegerField(default=0)
    rows_parsed = models.IntegerField(default=0)
    trades_created = models.IntegerField(default=0)
    trades_skipped = models.IntegerField(default=0)
    trades_failed = models.IntegerField(default=0)

    class Meta:
        ordering = ["-imported_at"]

    def __str__(self) -> str:
        return f"{self.source} import #{self.pk} for {self.journal}"


class TradeImport(models.Model):
    """Tracks which external trades have been imported, enabling deduplication."""

    trade = models.OneToOneField(Trade, on_delete=models.CASCADE, related_name="import_record")
    batch = models.ForeignKey(ImportBatch, on_delete=models.CASCADE, related_name="imported_trades")
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name="trade_imports")
    source = models.CharField(max_length=50)
    external_id = models.CharField(max_length=100)
    raw_profit = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    raw_data = models.JSONField(default=dict)

    class Meta:
        unique_together = [("journal", "source", "external_id")]

    def __str__(self) -> str:
        return f"{self.source}:{self.external_id}"


class CoachTask(models.Model):
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name="coach_tasks")
    title = models.CharField(max_length=100)
    instructions = models.TextField(max_length=4000)
    configuration = models.JSONField(default=dict)
    frequency = models.CharField(max_length=10, choices=[(x, x.title()) for x in ("once", "daily", "weekly", "monthly")])
    local_time = models.TimeField()
    timezone = models.CharField(max_length=64, default="UTC")
    start_date = models.DateField()
    enabled = models.BooleanField(default=True)
    next_run_at = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class CoachTaskRun(models.Model):
    task = models.ForeignKey(CoachTask, on_delete=models.CASCADE, related_name="runs")
    status = models.CharField(max_length=10, default="running")
    output = models.TextField(blank=True)
    evidence = models.JSONField(default=list, blank=True)
    error = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-created_at"]


class TradeDraft(models.Model):
    trade = models.ForeignKey(Trade, null=True, blank=True, on_delete=models.CASCADE, related_name="cloud_drafts")
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name="trade_drafts")
    scope = models.CharField(max_length=30)
    data = models.JSONField(default=dict, blank=True)
    revision = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["journal", "scope"], name="unique_journal_draft_scope")]


class TradeDraftImage(models.Model):
    draft = models.ForeignKey(TradeDraft, on_delete=models.CASCADE, related_name="images")
    digest = models.CharField(max_length=64)
    content = models.BinaryField()
    content_type = models.CharField(max_length=30)
    name = models.CharField(max_length=200)
    size = models.PositiveIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["draft", "digest"], name="unique_draft_image_digest")]
