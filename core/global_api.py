from django.db.models import F
from rest_framework import generics, serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .global_scope import resolve_scope
from .global_analytics import performance
from .serializers import TradeSerializer, JournalSerializer


class TradeJournalSerializer(JournalSerializer):
    """The journal shown beside each trade, without its balance (one query per row)."""
    class Meta(JournalSerializer.Meta):
        fields = tuple(f for f in JournalSerializer.Meta.fields if f != "current_balance")

from .pagination import JournalPagination


class GlobalTradeSerializer(TradeSerializer):
    journal = TradeJournalSerializer(read_only=True)

    class Meta(TradeSerializer.Meta):
        fields = (*TradeSerializer.Meta.fields, "journal", "is_synthetic")

    def get_effective_status(self, trade):
        return trade.scope_status


class GlobalTradesView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = GlobalTradeSerializer
    pagination_class = JournalPagination

    def get_queryset(self):
        qs, _, _, _ = resolve_scope(self.request)
        fields = self.request.query_params.get("ordering", "-entry_datetime,-id").split(",")
        allowed = {"entry_datetime", "exit_datetime", "id", "pnl_r", "asset__symbol", "journal__name", "created_at"}
        if any(field.lstrip("-") not in allowed for field in fields):
            raise serializers.ValidationError({"ordering": "Unsupported ordering field; money cannot be ranked across currencies."})
        ordering = [F(field.lstrip("-")).desc(nulls_last=True) if field.startswith("-") else F(field).asc(nulls_last=True) for field in fields]
        ordering.append(F("id").asc())
        return qs.select_related("journal", "asset", "setup").prefetch_related("emotions", "mistakes", "screenshots").order_by(*ordering)


class GlobalPerformanceView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs, journals, metadata, zone = resolve_scope(request, performance=True)
        return Response(performance(qs, journals, metadata, zone, request.query_params, details=request.path.endswith("/analytics/performance/")))
