from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import FeedbackCampaign, FeedbackResponse, FeedbackToken


@admin.register(FeedbackCampaign)
class FeedbackCampaignAdmin(SimpleHistoryAdmin):
    list_display = ["title", "staff", "audience", "academic_year", "is_active", "response_count"]
    list_filter = ["audience", "is_active", "academic_year"]
    search_fields = ["title", "staff__user__email"]


@admin.register(FeedbackToken)
class FeedbackTokenAdmin(SimpleHistoryAdmin):
    list_display = ["campaign", "token", "created_at", "expires_at", "used_at"]
    list_filter = ["campaign"]
    readonly_fields = ["token"]


@admin.register(FeedbackResponse)
class FeedbackResponseAdmin(SimpleHistoryAdmin):
    list_display = ["campaign", "overall_score", "submitted_at"]
    list_filter = ["campaign"]
    readonly_fields = ["scores", "overall_score", "comment", "submitted_at", "campaign"]

    def has_add_permission(self, request):
        return False
