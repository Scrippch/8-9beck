from django.db.models import F, Window
from django.db.models.functions import Rank
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import GameSession, Leaderboard, PlayerAchievement, UserProfile
from .quests import daily_quest_for
from .serializers import (
    GameLoginSerializer,
    GameSessionSerializer,
    LeaderboardFilterSerializer,
    LeaderboardSerializer,
    PlayerAchievementSerializer,
    ProfileSerializer,
    PublicProfileSerializer,
    RegisterSerializer,
)
from .services import CompletedRunError, save_run


class RegisterView(generics.CreateAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = RegisterSerializer


class GameLoginView(TokenObtainPairView):
    serializer_class = GameLoginSerializer


class PublicProfileView(generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = PublicProfileSerializer
    queryset = UserProfile.objects.filter(user__is_active=True).select_related("user")
    lookup_field = "user__username"
    lookup_url_kwarg = "username"


class ProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = ProfileSerializer

    def get_object(self):
        return self.request.user.profile


class SaveRunView(APIView):
    def put(self, request, run_id):
        serializer = GameSessionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            session, created, quest = save_run(request.user, run_id, serializer.validated_data)
        except CompletedRunError:
            return Response({"detail": "Эта игра уже завершена."}, status=status.HTTP_409_CONFLICT)
        data = GameSessionSerializer(session).data
        if quest is not None:
            data["daily_quest"] = quest
        return Response(
            data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class LatestSaveView(generics.RetrieveAPIView):
    serializer_class = GameSessionSerializer

    def get_object(self):
        session = GameSession.objects.filter(user=self.request.user).first()
        if session is None:
            raise NotFound("У игрока пока нет сохранений.")
        return session


class LeaderboardView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = LeaderboardSerializer

    def get_queryset(self):
        filters = LeaderboardFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        options = filters.validated_data
        results = Leaderboard.objects.filter(session__user__is_active=True)
        if "difficulty" in options:
            results = results.filter(session__difficulty=options["difficulty"])
        if "date_from" in options:
            results = results.filter(date_achieved__date__gte=options["date_from"])
        if "date_to" in options:
            results = results.filter(date_achieved__date__lte=options["date_to"])
        # Сначала фильтруем период и сложность, затем считаем места в выборке.
        return results.select_related("session__user").annotate(
            current_rank=Window(expression=Rank(), order_by=F("score").desc()),
        ).order_by("-score", "date_achieved", "pk")


class AchievementsView(generics.ListAPIView):
    serializer_class = PlayerAchievementSerializer

    def get_queryset(self):
        return self.request.user.earned_achievements.select_related("achievement").order_by("-created_at", "pk")


class DailyQuestView(APIView):
    def get(self, request):
        return Response(daily_quest_for(request.user))
