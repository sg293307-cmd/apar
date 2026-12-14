from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import APAR, AcademicYear, Parameter, Rating, RatingOverrideLog, StaffProfile


class RatingInline(admin.TabularInline):
    model = Rating
    extra = 0
    fields = ["parameter", "evidence_score", "suggested_band", "final_band", "is_overridden", "officer"]
    readonly_fields = ["is_overridden"]


@admin.register(AcademicYear)
class AcademicYearAdmin(SimpleHistoryAdmin):
    list_display = ["name", "start_date", "end_date", "review_deadline", "is_active"]
    list_editable = ["is_active"]


@admin.register(Parameter)
class ParameterAdmin(SimpleHistoryAdmin):
    list_display = ["order", "name", "category", "weight", "is_active"]
    list_editable = ["weight", "is_active"]
    prepopulated_fields = {"code": ("name",)}


@admin.register(StaffProfile)
class StaffProfileAdmin(SimpleHistoryAdmin):
    list_display = ["employee_code", "user", "designation", "department", "employment_type", "is_active"]
    list_filter = ["department", "employment_type", "is_active"]
    search_fields = ["employee_code", "user__email", "user__first_name", "user__last_name"]
    autocomplete_fields = ["user", "reporting_officer", "reviewing_officer"]


@admin.register(APAR)
class APARAdmin(SimpleHistoryAdmin):
    list_display = ["staff", "academic_year", "status", "overall_score", "final_overall_band", "finalized_at"]
    list_filter = ["status", "academic_year", "staff__department"]
    search_fields = ["staff__user__email", "staff__user__first_name", "staff__employee_code"]
    inlines = [RatingInline]
    readonly_fields = ["overall_score", "suggested_overall_band"]


@admin.register(Rating)
class RatingAdmin(SimpleHistoryAdmin):
    list_display = ["apar", "parameter", "suggested_band", "final_band", "is_overridden", "officer"]
    list_filter = ["final_band", "suggested_band", "is_overridden", "parameter"]
    search_fields = ["apar__staff__user__email"]


@admin.register(RatingOverrideLog)
class RatingOverrideLogAdmin(admin.ModelAdmin):
    list_display = ["parameter", "apar", "old_band", "new_band", "officer", "created_at"]
    list_filter = ["old_band", "new_band"]
    readonly_fields = [field.name for field in RatingOverrideLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
