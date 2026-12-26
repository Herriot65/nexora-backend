from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.db import transaction, IntegrityError
from django.db.models import ProtectedError, Case, When, F, Q, Value, FloatField, ExpressionWrapper
from django.shortcuts import get_object_or_404
from rest_framework import filters, generics, status, viewsets, serializers
from rest_framework.parsers import MultiPartParser, JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .filters import TradeFilter, JournalTradeFilterBackend, TradeOrderingFilter
from .models import Asset, EmotionTag, Journal, JournalOption, MistakeTag, SetupTag, Trade, TradeScreenshot, TradeCustomField
from . import builtin_conversion, custom_field_types, field_conversion, field_options, journal_options
from .pagination import JournalPagination, TradePagination
from .permissions import IsJournalOwner
from .serializers import (
    AssetSerializer,
    EmotionTagSerializer,
    JournalSerializer,
    MistakeTagSerializer,
    SetupTagSerializer,
    TradeScreenshotSerializer,
    TradeSerializer,
    AnalyticsTradeSerializer,
    TradeCustomFieldSerializer,
)
from .services import (
    BreakEven,
    refresh_trade_capital,
    get_career_data,
    get_dashboard_summary,
    get_equity_curve,
    get_performance_by_day,
    get_performance_by_hour,
    get_pnl_by_setup,
    get_win_loss_distribution,
    recompute_imported_pnl,
)
from .synthetic_data import generate_synthetic_trades, remove_synthetic_trades


class JournalViewSet(viewsets.ModelViewSet):
    serializer_class = JournalSerializer
    permission_classes = [IsAuthenticated, IsJournalOwner]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return Journal.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def perform_update(self, serializer):
        old_capital = serializer.instance.starting_capital
        old_basis = serializer.instance.risk_capital
        journal = serializer.save()
        if journal.starting_capital != old_capital:
            recompute_imported_pnl(journal)
        # Switching the capital choice measures every trade again; in balance mode a new starting
        # capital moves every balance.
        if journal.risk_capital != old_basis:
            refresh_trade_capital(journal, reset=True)
        elif journal.starting_capital != old_capital:
            refresh_trade_capital(journal)

    def perform_destroy(self, instance):
        with transaction.atomic():
            instance.trades.all().delete()
            instance.delete()


class JournalScopedMixin:
    """Resolves and validates the journal from URL kwargs, scoped to the request user."""

    def get_journal(self) -> Journal:
        if not hasattr(self, "_journal"):
            self._journal = get_object_or_404(
                Journal, pk=self.kwargs["journal_id"], user=self.request.user
            )
        return self._journal


class CatalogListCreateView(JournalScopedMixin, generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    model = None

    def get_queryset(self):
        return self.model.objects.filter(journal=self.get_journal())

    def perform_create(self, serializer):
        serializer.save(journal=self.get_journal())


class CatalogDetailView(JournalScopedMixin, generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAuthenticated]
    model = None
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return self.model.objects.filter(journal=self.get_journal())

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            instance.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        except ProtectedError:
            instance.is_archived = True
            instance.save(update_fields=["is_archived"])
            serializer = self.get_serializer(instance)
            return Response(serializer.data)


class AssetListCreateView(CatalogListCreateView):
    serializer_class = AssetSerializer
    model = Asset


class AssetDetailView(CatalogDetailView):
    serializer_class = AssetSerializer
    model = Asset


class EmotionTagListCreateView(CatalogListCreateView):
    serializer_class = EmotionTagSerializer
    model = EmotionTag


class EmotionTagDetailView(CatalogDetailView):
    serializer_class = EmotionTagSerializer
    model = EmotionTag


class MistakeTagListCreateView(CatalogListCreateView):
    serializer_class = MistakeTagSerializer
    model = MistakeTag


class MistakeTagDetailView(CatalogDetailView):
    serializer_class = MistakeTagSerializer
    model = MistakeTag


class SetupTagListCreateView(CatalogListCreateView):
    serializer_class = SetupTagSerializer
    model = SetupTag


class SetupTagDetailView(CatalogDetailView):
    serializer_class = SetupTagSerializer
    model = SetupTag


def _option_data(option):
    return {"id": option.id, "kind": option.kind, "value": option.value, "label": option.label,
            "position": option.position, "is_archived": option.is_archived}


def _clean_option_label(kind, label):
    limit = JournalOption.MAX_LENGTH[kind]
    if not isinstance(label, str) or not label.strip() or len(label.strip()) > limit or label.strip() == "__not_set__":
        raise serializers.ValidationError({"label": f"Enter a name of 1–{limit} characters."})
    return label.strip()


def _clash(journal, kind, text, exclude=None):
    """Another choice of this kind already uses this text as its value or its name."""
    others = JournalOption.objects.filter(journal=journal, kind=kind, is_archived=False)
    if exclude is not None:
        others = others.exclude(pk=exclude.pk)
    return others.filter(Q(value__iexact=text) | Q(label__iexact=text)).exists()


class JournalOptionListCreateView(JournalScopedMixin, APIView):
    """
    GET  /api/journals/{id}/options/?kind=trend  — the journal's choices (archived ones included)
    POST /api/journals/{id}/options/             — {kind, label, value?}: add a choice
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, journal_id):
        journal = self.get_journal()
        journal_options.sync(journal)
        options = JournalOption.objects.filter(journal=journal)
        kind = request.query_params.get("kind")
        if kind:
            if kind not in JournalOption.MAX_LENGTH:
                raise serializers.ValidationError({"kind": "Use timeframe, trend or session."})
            options = options.filter(kind=kind)
        return Response([_option_data(option) for option in options])

    def post(self, request, journal_id):
        journal = self.get_journal()
        journal_options.sync(journal)
        kind = request.data.get("kind")
        if kind not in JournalOption.MAX_LENGTH:
            raise serializers.ValidationError({"kind": "Use timeframe, trend or session."})
        label = _clean_option_label(kind, request.data.get("label"))
        value = request.data.get("value") or label
        if not isinstance(value, str) or not value.strip():
            raise serializers.ValidationError({"value": "Enter a value."})
        value = value.strip()[: JournalOption.MAX_LENGTH[kind]]
        with transaction.atomic():
            existing = JournalOption.objects.select_for_update().filter(journal=journal, kind=kind, value__iexact=value).first()
            if existing is not None:
                if not existing.is_archived:
                    raise serializers.ValidationError({"label": "This option already exists."})
                # Adding back a removed choice restores it, so its old trades join it again.
                existing.is_archived = False
                existing.label = label
                existing.position = journal_options.next_position(journal, kind)
                existing.save(update_fields=["is_archived", "label", "position"])
                return Response(_option_data(existing))
            if _clash(journal, kind, label):
                raise serializers.ValidationError({"label": "This option already exists."})
            if JournalOption.objects.filter(journal=journal, kind=kind, is_archived=False).count() >= 100:
                raise serializers.ValidationError({"label": "Use up to 100 options."})
            option = JournalOption.objects.create(journal=journal, kind=kind, value=value, label=label,
                                                  position=journal_options.next_position(journal, kind))
        return Response(_option_data(option), status=status.HTTP_201_CREATED)


class JournalOptionDetailView(JournalScopedMixin, APIView):
    """PATCH /api/journals/{id}/options/{pk}/ — {label?, position?, is_archived?}. Choices are never deleted."""

    permission_classes = [IsAuthenticated]

    def patch(self, request, journal_id, pk):
        journal = self.get_journal()
        option = get_object_or_404(JournalOption, pk=pk, journal=journal)
        if not request.data or set(request.data) - {"label", "position", "is_archived"}:
            raise serializers.ValidationError("Only the name, position and archived state can be changed.")
        changed = []
        if "label" in request.data:
            label = _clean_option_label(option.kind, request.data["label"])
            if _clash(journal, option.kind, label, exclude=option):
                raise serializers.ValidationError({"label": "This option already exists."})
            option.label = label
            changed.append("label")
        if "position" in request.data:
            position = request.data["position"]
            if type(position) is not int or not 0 <= position <= 10000:
                raise serializers.ValidationError({"position": "Enter a position from 0 to 10000."})
            option.position = position
            changed.append("position")
        if "is_archived" in request.data:
            if not isinstance(request.data["is_archived"], bool):
                raise serializers.ValidationError({"is_archived": "Use true or false."})
            if not request.data["is_archived"] and _clash(journal, option.kind, option.label, exclude=option):
                raise serializers.ValidationError({"label": "This option already exists."})
            option.is_archived = request.data["is_archived"]
            changed.append("is_archived")
        option.save(update_fields=changed)
        return Response(_option_data(option))


class TradeCustomFieldListCreateView(CatalogListCreateView):
    serializer_class = TradeCustomFieldSerializer
    model = TradeCustomField
    pagination_class = None

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "journal": self.get_journal()}

    def perform_create(self, serializer):
        try:
            with transaction.atomic():
                serializer.save(journal=self.get_journal())
        except IntegrityError:
            raise serializers.ValidationError({"label": "A field with this name already exists in this section."})


class TradeCustomFieldFromBuiltInView(JournalScopedMixin, APIView):
    """Give a built-in field another type by copying its values into a new custom field."""
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        result = builtin_conversion.convert(self.get_journal(), request.data)
        if isinstance(result, Response):
            return result
        definition, value, lost = result
        data = TradeCustomFieldSerializer(definition, context={"request": request, "journal": self.get_journal()}).data
        return Response({**data, "value": value, "cleared": lost}, status=status.HTTP_201_CREATED)


class BuiltInFieldDeleteView(JournalScopedMixin, APIView):
    """Delete optional built-in trade fields and every value saved in them.

    POST {"fields": [...], "dry_run": true} only counts what would go."""
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        from . import field_deletion
        fields = request.data.get("fields") if isinstance(request.data, dict) else None
        if not isinstance(fields, list) or not fields or not all(isinstance(f, str) for f in fields):
            raise serializers.ValidationError({"fields": "List the fields to delete."})
        unknown = sorted(set(fields) - field_deletion.DELETABLE)
        if unknown:
            raise serializers.ValidationError({"fields": f"These fields can't be deleted: {', '.join(unknown)}."})
        journal = self.get_journal()
        fields = sorted(set(fields))
        if request.data.get("dry_run"):
            return Response(field_deletion.preview(journal, fields))
        counts = field_deletion.delete_fields(journal, fields)
        return Response({**counts, "deleted_fields": journal.deleted_fields})


class TradeCustomFieldDeleteView(JournalScopedMixin, generics.DestroyAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = TradeCustomFieldSerializer

    def get_queryset(self):
        return TradeCustomField.objects.filter(journal=self.get_journal())

    def patch(self, request, *args, **kwargs):
        instance = self.get_object()
        if isinstance(request.data, dict) and "field_type" in request.data:
            return self.change_type(instance, request.data)
        if not request.data or set(request.data) - {"label", "options", "config"}:
            raise serializers.ValidationError("Only field names, choices and settings can be edited.")
        changed = []
        if "label" in request.data:
            label = request.data["label"]
            if not isinstance(label, str) or not 1 <= len(label.strip()) <= 80:
                raise serializers.ValidationError({"label": "Enter a field name of 1–80 characters."})
            label = label.strip()
            if TradeCustomField.objects.filter(journal=instance.journal, section=instance.section, label__iexact=label).exclude(pk=instance.pk).exists():
                raise serializers.ValidationError({"label": "A field with this name already exists in this section."})
            instance.label = label
            changed.append("label")
        if "options" in request.data:
            if instance.field_type not in custom_field_types.OPTION_TYPES:
                raise serializers.ValidationError({"options": "Only dropdown and multi-select choices can be edited."})
            key = str(instance.pk)
            used = custom_field_types.used_option_ids(instance.field_type, (
                values.get(key)
                for values in Trade.objects.filter(journal=instance.journal, custom_fields__has_key=key).values_list("custom_fields", flat=True)
            ))
            try:
                # Known IDs are renames, labels alone are new choices; a removed choice that
                # trades still use is archived so their history keeps its name.
                instance.options = field_options.merge(instance.options, request.data["options"], used)
            except field_options.OptionError as error:
                raise serializers.ValidationError({"options": str(error)})
            changed.append("options")
        if "config" in request.data:
            try:
                config = custom_field_types.clean_config(instance.field_type, {**(instance.config or {}), **(request.data["config"] or {})} if isinstance(request.data["config"], dict) else request.data["config"])
            except custom_field_types.ConfigError as error:
                raise serializers.ValidationError({"config": str(error)})
            if instance.field_type == "rating" and config.get("style") != (instance.config or {}).get("style", "stars") and Trade.objects.filter(journal=instance.journal, custom_fields__has_key=str(instance.pk)).exists():
                raise serializers.ValidationError({"config": "Trades already use this rating, so its style can't change."})
            if instance.field_type == "date" and (instance.config or {}).get("time") and not config.get("time") and Trade.objects.filter(journal=instance.journal, custom_fields__has_key=str(instance.pk)).exists():
                raise serializers.ValidationError({"config": "Trades already hold times for this date, so the time can't be turned off."})
            if instance.field_type == "date" and (instance.config or {}).get("end") and not config.get("end") and any("/" in str((values or {}).get(str(instance.pk), "")) for values in Trade.objects.filter(journal=instance.journal, custom_fields__has_key=str(instance.pk)).values_list("custom_fields", flat=True)):
                raise serializers.ValidationError({"config": "Trades already hold end dates for this date, so the end date can't be turned off."})
            instance.config = config
            changed.append("config")
        try:
            with transaction.atomic():
                instance.save(update_fields=changed)
        except IntegrityError:
            raise serializers.ValidationError({"label": "A field with this name already exists in this section."})
        return Response(self.get_serializer(instance).data)

    def change_type(self, instance, data):
        """Give the field another type and convert the values its trades hold, all or nothing.

        Values that don't fit the new type are only cleared with ``clear_values``; without it the
        answer is a 409 with their count. ``value`` is the unsaved value in an open trade form; its
        converted form comes back so the form can go on.
        """
        if set(data) - {"field_type", "label", "options", "config", "value", "clear_values"}:
            raise serializers.ValidationError("Only field names, types, choices and settings can be edited.")
        field_type, clear = data["field_type"], data.get("clear_values", False)
        if field_type not in dict(TradeCustomField.TYPE_CHOICES):
            raise serializers.ValidationError({"field_type": "Pick a valid field type."})
        if not isinstance(clear, bool):
            raise serializers.ValidationError({"clear_values": "Send true or false."})
        with transaction.atomic():
            instance = TradeCustomField.objects.select_for_update().get(pk=instance.pk)
            if instance.field_type == field_type:
                raise serializers.ValidationError({"field_type": "This field already has this type."})
            if instance.role:
                raise serializers.ValidationError({"field_type": "This field is built in, so its type can't change."})
            if instance.field_type == "files" and TradeScreenshot.objects.filter(trade__journal=instance.journal, section=f"field:{instance.pk}").exists():
                raise serializers.ValidationError({"field_type": "Remove this field's images from your trades before changing its type."})
            label = data.get("label", instance.label)
            if not isinstance(label, str) or not 1 <= len(label.strip()) <= 80:
                raise serializers.ValidationError({"label": "Enter a field name of 1–80 characters."})
            label = label.strip()
            if TradeCustomField.objects.filter(journal=instance.journal, section=instance.section, label__iexact=label).exclude(pk=instance.pk).exists():
                raise serializers.ValidationError({"label": "A field with this name already exists in this section."})
            try:
                config = custom_field_types.clean_config(field_type, data.get("config"))
                if field_type == "formula" and not config.get("expression"):
                    raise custom_field_types.ConfigError("Write the formula.")
            except custom_field_types.ConfigError as error:
                raise serializers.ValidationError({"config": str(error)})
            new_options = data.get("options", [])
            if field_type not in custom_field_types.OPTION_TYPES and new_options:
                raise serializers.ValidationError({"options": "Options are only supported for dropdown and multi-select fields."})
            both_choices = {instance.field_type, field_type} <= custom_field_types.OPTION_TYPES
            try:
                # Between the two choice types the choices and their IDs carry over as they are.
                options = field_options.normalize(instance.options) if both_choices else field_options.build_new(new_options)
            except field_options.OptionError as error:
                raise serializers.ValidationError({"options": str(error)})

            converter = field_conversion.Converter(instance, field_type, config, options)
            key, lost, trades = str(instance.pk), 0, []
            for trade in Trade.objects.select_for_update().filter(journal=instance.journal, custom_fields__has_key=key).order_by("id").only("id", "custom_fields"):
                values = dict(trade.custom_fields)
                old = values.pop(key)
                if old not in (None, "", []):
                    converted = converter.convert(old)
                    if converted is None:
                        lost += 1
                    else:
                        values[key] = converted
                trade.custom_fields = values
                trades.append(trade)
            open_value = data.get("value")
            converted_open = None if open_value in (None, "", []) else converter.convert(open_value)
            if not lost and open_value not in (None, "", []) and converted_open is None and instance.field_type != "formula":
                lost = 1
            if lost and not clear:
                return Response({"detail": "Some saved values don't fit the new type.", "lost": lost}, status=status.HTTP_409_CONFLICT)
            if field_type == "select" and not field_options.active(options):
                raise serializers.ValidationError({"options": "Add at least one dropdown option."})
            instance.label, instance.field_type, instance.config, instance.options = label, field_type, config, options
            try:
                with transaction.atomic():
                    instance.save(update_fields=["label", "field_type", "config", "options"])
            except IntegrityError:
                raise serializers.ValidationError({"label": "A field with this name already exists in this section."})
            Trade.objects.bulk_update(trades, ["custom_fields"], batch_size=200)
        return Response({**self.get_serializer(instance).data, "value": converted_open})

    def perform_destroy(self, instance):
        if instance.role in TradeCustomField.PROTECTED_ROLES:
            # The side picker needs its Buy and Sell label lists; rename or edit their options instead.
            raise serializers.ValidationError({"role": "Side label fields can be renamed or edited, but not deleted."})
        if instance.field_type == "files":
            # An Images field keeps its pictures as screenshots tagged with the field; they go with it.
            from .supabase_client import delete_screenshot
            for screenshot in TradeScreenshot.objects.filter(trade__journal=instance.journal, section=f"field:{instance.pk}"):
                try:
                    delete_screenshot(screenshot.image_url)
                except Exception:  # Storage cleanup is best effort; the row still goes.
                    pass
                screenshot.delete()
        with transaction.atomic():
            for trade in Trade.objects.select_for_update().filter(journal=instance.journal):
                values = dict(trade.custom_fields or {})
                if str(instance.pk) in values:
                    del values[str(instance.pk)]
                    trade.custom_fields = values
                    trade.save(update_fields=["custom_fields"])
            instance.delete()


class TradeListCreateView(JournalScopedMixin, generics.ListCreateAPIView):
    serializer_class = TradeSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = TradePagination
    filter_backends = [JournalTradeFilterBackend, filters.SearchFilter, TradeOrderingFilter]
    filterset_class = TradeFilter
    search_fields = ["asset__symbol", "notes"]
    ordering_fields = ["entry_datetime", "created_at", "pnl_r", "pnl_amount", "pnl_percent", "display_pnl_r", "asset__symbol", "id"]
    ordering = ["-entry_datetime", "-id"]

    def get_serializer_class(self):
        if self.request.method == "GET" and self.request.query_params.get("compact") == "1":
            return AnalyticsTradeSerializer
        return TradeSerializer

    def get_queryset(self):
        queryset = (
            Trade.objects.filter(journal=self.get_journal())
            .annotate(
                pnl_percent=Case(When(capital_basis__gt=0, then=ExpressionWrapper(F("pnl_amount") * Value(100.0) / F("capital_basis"), output_field=FloatField())), default=Value(None), output_field=FloatField()),
                display_pnl_r=Case(When(risk_amount__gt=0, then=ExpressionWrapper(F("pnl_amount") * Value(1.0) / F("risk_amount"), output_field=FloatField())), When(pnl_amount__isnull=False, then=Value(None)), default=F("pnl_r"), output_field=FloatField()),
            )
            .select_related("asset", "setup")
            .prefetch_related("emotions", "mistakes")
        )

        if self.request.method == "GET" and self.request.query_params.get("compact") == "1":
            return queryset.defer("notes", "notes_document")
        return queryset.prefetch_related("screenshots")

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["journal"] = self.get_journal()
        return context

    def perform_create(self, serializer):
        trade = serializer.save(journal=self.get_journal())
        _refresh_balances(trade)


def _refresh_balances(trade):
    """In balance mode a trade's result moves the capital of the trades after it."""
    if trade.journal.risk_capital == "balance" and refresh_trade_capital(trade.journal):
        trade.refresh_from_db()


class TradeDetailView(JournalScopedMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = TradeSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return (
            Trade.objects.filter(journal=self.get_journal())
            .select_related("asset", "setup")
            .prefetch_related("emotions", "mistakes", "screenshots")
        )

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["journal"] = self.get_journal()
        return context

    def perform_update(self, serializer):
        _refresh_balances(serializer.save())

    def perform_destroy(self, instance):
        journal = instance.journal
        super().perform_destroy(instance)
        if journal.risk_capital == "balance":
            refresh_trade_capital(journal)


class _AnalyticsBase(JournalScopedMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get_trade_queryset(self):
        return Trade.objects.filter(journal=self.get_journal())

    def get_be_threshold(self):
        return BreakEven.of(self.get_journal())


class DashboardSummaryView(_AnalyticsBase):
    def get(self, request, journal_id):
        return Response(get_dashboard_summary(self.get_trade_queryset(), self.get_be_threshold()))


class EquityCurveView(_AnalyticsBase):
    allowed_periods = {"weekly", "monthly", "yearly"}

    def get(self, request, journal_id):
        period = request.query_params.get("period", "weekly")
        if period not in self.allowed_periods:
            period = "weekly"
        return Response(get_equity_curve(self.get_trade_queryset(), period=period))


class WinLossDistributionView(_AnalyticsBase):
    def get(self, request, journal_id):
        return Response(get_win_loss_distribution(self.get_trade_queryset(), self.get_be_threshold()))


class PnlBySetupView(_AnalyticsBase):
    def get(self, request, journal_id):
        return Response(get_pnl_by_setup(self.get_trade_queryset()))


class CareerView(_AnalyticsBase):
    def get(self, request, journal_id):
        return Response(get_career_data(self.get_trade_queryset(), self.get_be_threshold()))


def _parse_tz(request) -> tuple[ZoneInfo, str | None]:
    """Return (ZoneInfo, error_message). error_message is None on success."""
    tz_name = request.query_params.get("tz", request.user.timezone or "UTC")
    try:
        return ZoneInfo(tz_name), None
    except (ZoneInfoNotFoundError, KeyError):
        return None, f"Unknown timezone: '{tz_name}'. Use an IANA name such as 'America/New_York'."


class PerformanceByDayView(_AnalyticsBase):
    def get(self, request, journal_id):
        tz, err = _parse_tz(request)
        if err:
            return Response({"error": err}, status=status.HTTP_400_BAD_REQUEST)
        return Response(get_performance_by_day(self.get_trade_queryset(), tz=tz, threshold=self.get_be_threshold()))


class PerformanceByHourView(_AnalyticsBase):
    def get(self, request, journal_id):
        tz, err = _parse_tz(request)
        if err:
            return Response({"error": err}, status=status.HTTP_400_BAD_REQUEST)
        return Response(get_performance_by_hour(self.get_trade_queryset(), tz=tz, threshold=self.get_be_threshold()))


class SyntheticDataView(JournalScopedMixin, APIView):
    """
    GET    — report whether synthetic data is enabled and can be enabled
    POST   — generate synthetic trades (only when the journal has no trades)
    DELETE — remove synthetic trades and the catalog records they created
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, journal_id):
        journal = self.get_journal()
        trade_count = journal.trades.count()
        return Response(
            {
                "enabled": journal.synthetic_data_enabled,
                "trade_count": trade_count,
                "can_enable": trade_count == 0,
            }
        )

    def post(self, request, journal_id):
        journal = self.get_journal()

        if journal.synthetic_data_enabled:
            return Response(
                {
                    "enabled": True,
                    "trade_count": journal.trades.count(),
                    "trades_created": 0,
                }
            )

        if journal.trades.exists():
            return Response(
                {
                    "success": False,
                    "error": (
                        "Synthetic data can only be enabled on a journal with no "
                        "existing trades."
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            result = generate_synthetic_trades(journal)
            journal.synthetic_data_enabled = True
            journal.synthetic_catalog_ids = result["catalog_ids"]
            journal.save(
                update_fields=["synthetic_data_enabled", "synthetic_catalog_ids"]
            )

        return Response(
            {
                "enabled": True,
                "trade_count": result["trades_created"],
                "trades_created": result["trades_created"],
            },
            status=status.HTTP_201_CREATED,
        )

    def delete(self, request, journal_id):
        journal = self.get_journal()

        with transaction.atomic():
            deleted = remove_synthetic_trades(journal)
            journal.synthetic_data_enabled = False
            journal.save(update_fields=["synthetic_data_enabled"])

        return Response({"enabled": False, "trades_deleted": deleted})


class TradeScreenshotView(JournalScopedMixin, APIView):
    """
    GET  /api/journals/{journal_id}/trades/{trade_id}/screenshots/  — list screenshots
    POST /api/journals/{journal_id}/trades/{trade_id}/screenshots/  — upload a screenshot
    DELETE /api/journals/{journal_id}/trades/{trade_id}/screenshots/{pk}/  — delete a screenshot
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, JSONParser]

    def _get_trade(self, trade_id):
        return get_object_or_404(Trade, pk=trade_id, journal=self.get_journal())

    def get(self, request, journal_id, trade_id):
        trade = self._get_trade(trade_id)
        screenshots = trade.screenshots.all()
        return Response(TradeScreenshotSerializer(screenshots, many=True).data)

    def post(self, request, journal_id, trade_id):
        from .supabase_client import upload_screenshot

        trade = self._get_trade(trade_id)
        client_id = request.data.get("client_id") or None
        if client_id and (not isinstance(client_id, str) or len(client_id) > 100):
            raise serializers.ValidationError({"client_id": "Use an image identifier up to 100 characters."})
        if client_id:
            existing = trade.screenshots.filter(client_id=client_id).first()
            if existing:
                return Response(TradeScreenshotSerializer(existing).data)
        file_obj = request.FILES.get("file")
        if not file_obj:
            return Response({"error": "No file provided. Send the image as 'file'."}, status=status.HTTP_400_BAD_REQUEST)

        metadata = TradeScreenshotSerializer(data={"display_width": request.data.get("display_width", 100)})
        metadata.is_valid(raise_exception=True)
        try:
            image_url = upload_screenshot(trade.pk, file_obj)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as exc:
            return Response({"error": f"Upload failed: {exc}"}, status=status.HTTP_502_BAD_GATEWAY)

        section = request.data.get("section") or None
        screenshot = TradeScreenshot.objects.create(trade=trade, client_id=client_id, image_url=image_url, section=section, display_width=metadata.validated_data.get("display_width", 100))
        return Response(TradeScreenshotSerializer(screenshot).data, status=status.HTTP_201_CREATED)

    def patch(self, request, journal_id, trade_id, pk):
        trade = self._get_trade(trade_id)
        screenshot = get_object_or_404(TradeScreenshot, pk=pk, trade=trade)
        serializer = TradeScreenshotSerializer(screenshot, data={key: request.data[key] for key in ("display_width", "section") if key in request.data}, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, journal_id, trade_id, pk):
        from .supabase_client import delete_screenshot

        trade = self._get_trade(trade_id)
        screenshot = get_object_or_404(TradeScreenshot, pk=pk, trade=trade)

        try:
            delete_screenshot(screenshot.image_url)
        except Exception:
            pass  # best-effort; still remove DB record

        screenshot.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MT5ImportView(JournalScopedMixin, APIView):
    """
    POST /api/journals/{journal_id}/imports/mt5/

    Accepts a multipart/form-data upload with field "file" containing an MT5 HTML report.
    Parses, maps, and persists trades into the specified journal.
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, JSONParser]

    def post(self, request, journal_id):
        journal = self.get_journal()

        uploaded = request.FILES.get("file")
        if not uploaded:
            return Response(
                {"success": False, "error": "No file provided. Send the MT5 HTML report as 'file'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        content_type = uploaded.content_type or ""
        if not (
            "html" in content_type.lower()
            or uploaded.name.lower().endswith((".html", ".htm"))
        ):
            return Response(
                {"success": False, "error": "Uploaded file must be an HTML file (.html or .htm)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if journal.starting_capital <= 0:
            return Response(
                {
                    "success": False,
                    "error": (
                        "Journal starting capital must be greater than 0 to compute trade performance. "
                        "Update the journal's starting capital first."
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        from .importers.mt5.importer import import_mt5_html

        result = import_mt5_html(
            journal=journal,
            file=uploaded,
            filename=uploaded.name,
        )

        http_status = status.HTTP_200_OK if result.get("success") else status.HTTP_422_UNPROCESSABLE_ENTITY
        return Response(result, status=http_status)
