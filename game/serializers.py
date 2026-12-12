import json

from django.contrib.auth import get_user_model, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import GameSession, Leaderboard, PlayerAchievement, UserProfile
from .quests import daily_quest_for


User = get_user_model()


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True, max_length=128, trim_whitespace=False, style={"input_type": "password"},
    )

    class Meta:
        model = User
        fields = ["id", "username", "password"]

    def validate(self, attrs):
        try:
            password_validation.validate_password(attrs["password"], User(username=attrs["username"]))
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": error.messages}) from error
        return attrs

    def create(self, validated_data):
        try:
            with transaction.atomic():
                return User.objects.create_user(**validated_data)
        except IntegrityError as error:
            if User.objects.filter(username=validated_data["username"]).exists():
                raise serializers.ValidationError({"username": "Имя пользователя уже занято."}) from error
            raise


class GameLoginSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)
        data["daily_quest"] = daily_quest_for(self.user)
        return data


class PublicProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = UserProfile
        fields = ["username", "avatar", "bio"]


class ProfileSerializer(PublicProfileSerializer):
    class Meta(PublicProfileSerializer.Meta):
        fields = [*PublicProfileSerializer.Meta.fields, "date_of_birth"]

    def validate_date_of_birth(self, value):
        if value and value > timezone.localdate():
            raise serializers.ValidationError("Дата рождения не может быть в будущем.")
        return value


class GameSessionSerializer(serializers.ModelSerializer):
    difficulty = serializers.ChoiceField(choices=GameSession.Difficulty.choices)
    game_state = serializers.JSONField()
    score = serializers.IntegerField(min_value=0, max_value=2_147_483_647)
    level = serializers.IntegerField(min_value=1, max_value=2_147_483_647)
    time_played = serializers.IntegerField(min_value=0, max_value=2_147_483_647)
    is_completed = serializers.BooleanField()

    class Meta:
        model = GameSession
        fields = [
            "run_id", "difficulty", "game_state", "score", "level",
            "time_played", "is_completed", "created_at", "updated_at",
        ]
        read_only_fields = ["run_id"]

    def validate_game_state(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Состояние должно быть объектом JSON.")
        if len(json.dumps(value).encode("utf-8")) > 65_536:
            raise serializers.ValidationError("Максимальный размер состояния — 64 КиБ.")
        return value


class LeaderboardFilterSerializer(serializers.Serializer):
    difficulty = serializers.ChoiceField(choices=GameSession.Difficulty.choices, required=False)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)

    def validate(self, attrs):
        if "date_from" in attrs and "date_to" in attrs and attrs["date_from"] > attrs["date_to"]:
            raise serializers.ValidationError({"date_to": "Конец периода раньше начала."})
        return attrs


class LeaderboardSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="session.user.username")
    difficulty = serializers.CharField(source="session.difficulty")
    rank = serializers.IntegerField(source="current_rank")

    class Meta:
        model = Leaderboard
        fields = ["rank", "username", "difficulty", "score", "date_achieved"]


class PlayerAchievementSerializer(serializers.ModelSerializer):
    code = serializers.CharField(source="achievement.code")
    name = serializers.CharField(source="achievement.name")
    description = serializers.CharField(source="achievement.description")
    awarded_at = serializers.DateTimeField(source="created_at")

    class Meta:
        model = PlayerAchievement
        fields = ["code", "name", "description", "awarded_at"]
