from django.db import migrations


def create_first_win(apps, schema_editor):
    achievement = apps.get_model("game", "Achievement")
    achievement.objects.using(schema_editor.connection.alias).get_or_create(
        code="first-win",
        defaults={"name": "Первая игра", "description": "Завершить первую игру."},
    )


def remove_first_win(apps, schema_editor):
    achievement = apps.get_model("game", "Achievement")
    achievement.objects.using(schema_editor.connection.alias).filter(code="first-win").delete()


class Migration(migrations.Migration):
    dependencies = [("game", "0001_initial")]
    operations = [migrations.RunPython(create_first_win, remove_first_win)]
