from django import forms
from django.contrib import admin
from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
from django.http import HttpResponse
from django.template.response import TemplateResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from .models import Achievement, GameSession, Leaderboard, PlayerAchievement, UserProfile


EXPORT_FIELDS = {
    "user": ("Игрок", lambda session: session.user.get_username()),
    "created_at": ("Создано", lambda session: excel_date(session.created_at)),
    "updated_at": ("Последнее сохранение", lambda session: excel_date(session.updated_at)),
    "score": ("Очки", lambda session: session.score),
    "level": ("Уровень", lambda session: session.level),
    "difficulty": ("Сложность", lambda session: session.get_difficulty_display()),
    "time_played": ("Время игры (с)", lambda session: session.time_played),
    "is_completed": ("Завершена", lambda session: session.is_completed),
}


def excel_date(value):
    return timezone.make_naive(value)


class SessionExportForm(forms.Form):
    fields = forms.MultipleChoiceField(
        label="Столбцы отчёта",
        choices=[(key, label) for key, (label, _) in EXPORT_FIELDS.items()],
        widget=forms.CheckboxSelectMultiple,
        initial=["user", "updated_at", "score"],
    )


def session_workbook(sessions, fields):
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Игровые сессии")
    columns = [EXPORT_FIELDS[field] for field in EXPORT_FIELDS if field in fields]
    sheet.append([label for label, _ in columns])
    for session in sessions.select_related("user").iterator():
        row = []
        for _, get_value in columns:
            cell = WriteOnlyCell(sheet, value=get_value(session))
            if isinstance(cell.value, str):
                # Храним текст как текст, даже если он начинается с символа формулы.
                cell.data_type = "s"
            row.append(cell)
        sheet.append(row)
    return workbook


@admin.register(GameSession)
class GameSessionAdmin(admin.ModelAdmin):
    list_display = ("user", "difficulty", "score", "level", "is_completed", "updated_at")
    list_filter = ("difficulty", "is_completed", "updated_at")
    search_fields = ("user__username",)
    list_select_related = ("user",)
    actions = ("export_xlsx",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.action(description="Выгрузить выбранные сессии в XLSX", permissions=["view"])
    def export_xlsx(self, request, queryset):
        confirmed = "export_confirm" in request.POST
        form = SessionExportForm(request.POST if confirmed else None)
        if confirmed and form.is_valid():
            response = HttpResponse(
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": 'attachment; filename="game-sessions.xlsx"'},
            )
            session_workbook(queryset, form.cleaned_data["fields"]).save(response)
            return response

        context = {
            **self.admin_site.each_context(request),
            "title": "Выгрузка игровых сессий",
            "opts": self.model._meta,
            "form": form,
            "selected_ids": request.POST.getlist(ACTION_CHECKBOX_NAME),
            "action_checkbox_name": ACTION_CHECKBOX_NAME,
            "select_across": request.POST.get("select_across", "0"),
            "count": queryset.count(),
        }
        return TemplateResponse(request, "admin/game/session_export.html", context)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "bio", "updated_at")
    list_select_related = ("user",)
    search_fields = ("user__username", "bio")
    readonly_fields = ("user", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Leaderboard)
class LeaderboardAdmin(admin.ModelAdmin):
    list_display = ("session", "score", "rank", "date_achieved")
    list_filter = ("session__difficulty", "date_achieved")
    search_fields = ("session__user__username",)
    list_select_related = ("session__user",)
    ordering = ("-score", "date_achieved")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Achievement)
class AchievementAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "created_at")
    search_fields = ("name", "code")


@admin.register(PlayerAchievement)
class PlayerAchievementAdmin(admin.ModelAdmin):
    list_display = ("user", "achievement", "created_at")
    list_select_related = ("user", "achievement")
    list_filter = ("achievement",)
    search_fields = ("user__username", "achievement__name")
    autocomplete_fields = ("user", "achievement")
