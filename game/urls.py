from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from . import views


urlpatterns = [
    path("auth/register/", views.RegisterView.as_view(), name="register"),
    path("auth/login/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("profile/me/", views.ProfileView.as_view(), name="my-profile"),
    path("profiles/<str:username>/", views.PublicProfileView.as_view(), name="public-profile"),
    path("saves/latest/", views.LatestSaveView.as_view(), name="latest-save"),
    path("saves/<uuid:run_id>/", views.SaveRunView.as_view(), name="save-run"),
    path("leaderboard/", views.LeaderboardView.as_view(), name="leaderboard"),
    path("achievements/", views.AchievementsView.as_view(), name="achievements"),
    path("daily-quest/", views.DailyQuestView.as_view(), name="daily-quest"),
]
