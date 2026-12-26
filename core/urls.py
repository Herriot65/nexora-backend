from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .global_api import GlobalTradesView, GlobalPerformanceView

from .draft_api import TradeDraftView, TradeDraftImageView

from .coach_api import CoachChatStreamView, CoachChatView, CoachTaskViewSet

from .views import (
    AssetDetailView,
    AssetListCreateView,
    CareerView,
    DashboardSummaryView,
    EmotionTagDetailView,
    EmotionTagListCreateView,
    EquityCurveView,
    JournalViewSet,
    MistakeTagDetailView,
    MistakeTagListCreateView,
    MT5ImportView,
    PerformanceByDayView,
    PerformanceByHourView,
    PnlBySetupView,
    SetupTagDetailView,
    SetupTagListCreateView,
    SyntheticDataView,
    TradeDetailView,
    TradeListCreateView,
    TradeCustomFieldListCreateView,
    JournalOptionListCreateView,
    JournalOptionDetailView,
    TradeCustomFieldDeleteView,
    BuiltInFieldDeleteView,
    TradeCustomFieldFromBuiltInView,
    TradeScreenshotView,
    WinLossDistributionView,
)

router = DefaultRouter()
router.register("journals", JournalViewSet, basename="journal")

journal_nested = [
    path("drafts/<str:scope>/", TradeDraftView.as_view(), name="journal-trade-draft"),
    path("drafts/<str:scope>/images/<str:digest>/", TradeDraftImageView.as_view(), name="journal-trade-draft-image"),
    path("coach/chat/", CoachChatView.as_view(), name="coach-chat"),
    path("coach/chat/stream/", CoachChatStreamView.as_view(), name="coach-chat-stream"),
    path("coach/tasks/", CoachTaskViewSet.as_view({"get": "list", "post": "create"}), name="coach-tasks"),
    path("coach/tasks/<int:pk>/", CoachTaskViewSet.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"}), name="coach-task"),
    path("coach/tasks/<int:pk>/run/", CoachTaskViewSet.as_view({"post": "run"}), name="coach-task-run"),
    path("coach/tasks/<int:pk>/history/", CoachTaskViewSet.as_view({"get": "history"}), name="coach-task-history"),
    path("options/", JournalOptionListCreateView.as_view(), name="journal-options"),
    path("options/<int:pk>/", JournalOptionDetailView.as_view(), name="journal-option-detail"),
    path("custom-fields/", TradeCustomFieldListCreateView.as_view(), name="journal-custom-fields"),
    path("custom-fields/from-built-in/", TradeCustomFieldFromBuiltInView.as_view(), name="journal-custom-field-from-built-in"),
    path("custom-fields/<int:pk>/", TradeCustomFieldDeleteView.as_view(), name="journal-custom-field-delete"),
    path("built-in-fields/delete/", BuiltInFieldDeleteView.as_view(), name="journal-built-in-field-delete"),
    path("assets/", AssetListCreateView.as_view(), name="journal-assets"),
    path("assets/<int:pk>/", AssetDetailView.as_view(), name="journal-asset-detail"),
    path("emotion-tags/", EmotionTagListCreateView.as_view(), name="journal-emotion-tags"),
    path("emotion-tags/<int:pk>/", EmotionTagDetailView.as_view(), name="journal-emotion-tag-detail"),
    path("mistake-tags/", MistakeTagListCreateView.as_view(), name="journal-mistake-tags"),
    path("mistake-tags/<int:pk>/", MistakeTagDetailView.as_view(), name="journal-mistake-tag-detail"),
    path("setup-tags/", SetupTagListCreateView.as_view(), name="journal-setup-tags"),
    path("setup-tags/<int:pk>/", SetupTagDetailView.as_view(), name="journal-setup-tag-detail"),
    path("trades/", TradeListCreateView.as_view(), name="journal-trades"),
    path("trades/<int:pk>/", TradeDetailView.as_view(), name="journal-trade-detail"),
    path("trades/<int:trade_id>/screenshots/", TradeScreenshotView.as_view(), name="journal-trade-screenshots"),
    path("trades/<int:trade_id>/screenshots/<int:pk>/", TradeScreenshotView.as_view(), name="journal-trade-screenshot-detail"),
    path("dashboard/summary/", DashboardSummaryView.as_view(), name="journal-dashboard-summary"),
    path("analytics/equity-curve/", EquityCurveView.as_view(), name="journal-equity-curve"),
    path("analytics/win-loss-distribution/", WinLossDistributionView.as_view(), name="journal-win-loss"),
    path("analytics/pnl-by-setup/", PnlBySetupView.as_view(), name="journal-pnl-by-setup"),
    path("analytics/career/", CareerView.as_view(), name="journal-career"),
    path("analytics/performance-by-day/", PerformanceByDayView.as_view(), name="journal-performance-by-day"),
    path("analytics/performance-by-hour/", PerformanceByHourView.as_view(), name="journal-performance-by-hour"),
    path("imports/mt5/", MT5ImportView.as_view(), name="journal-import-mt5"),
    path("synthetic-data/", SyntheticDataView.as_view(), name="journal-synthetic-data"),
]

urlpatterns = router.urls + [
    path("trades/", GlobalTradesView.as_view(), name="global-trades"),
    path("dashboard/summary/", GlobalPerformanceView.as_view(), name="global-summary"),
    path("analytics/performance/", GlobalPerformanceView.as_view(), name="global-analytics"),
    path("journals/<int:journal_id>/", include(journal_nested)),
]
