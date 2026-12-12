# Backend браузерной игры

Учебный проект на Django и Django REST Framework. Игрок может сохранить состояние игры, продолжить с последнего сохранения и отправить результат в рейтинг. PostgreSQL хранит профили, сессии, результаты и достижения. Дополнительная функция — ежедневные задания.

## Запуск

Запустите Docker Desktop и откройте PowerShell в папке проекта.

```powershell
docker compose up -d --build
docker compose exec web python manage.py createsuperuser
```

Первая команда запускает Django и PostgreSQL. Django автоматически применяет миграции. Вторая команда предложит придумать имя и пароль администратора. Почту можно пропустить. VS Code нужен только для просмотра и редактирования кода.

По умолчанию в Docker используется `DJANGO_DEBUG=0`. Контейнер собирает статические файлы при запуске, поэтому стили админки и браузерного API доступны и при выключенном режиме отладки.

- [Админка](http://127.0.0.1:8000/admin/)
- [Таблица лидеров](http://127.0.0.1:8000/api/leaderboard/)
- [Регистрация игрока](http://127.0.0.1:8000/api/auth/register/)
- [Вход для просмотра API в браузере](http://127.0.0.1:8000/api-auth/login/)

Настройки по умолчанию рассчитаны на запуск на своём компьютере. Если порт 8000 занят или фронтенд запущен на другом адресе, выполните `Copy-Item .env.example .env` и поменяйте `PORT` или `CORS_ALLOWED_ORIGINS`. Для учебной демонстрации подойдёт `docker compose stop`. Данные сохраняются в Docker-томе `game_data`.

## API

Гостю доступны публичный профиль и рейтинг. Игрок использует `Authorization: Bearer <access>` для личных запросов. Администратор входит в Django Admin по имени и паролю.

| Метод | Путь | Назначение |
|---|---|---|
| POST | `/api/auth/register/` | Регистрация по `username` и `password` |
| POST | `/api/auth/login/` | Получить JWT `access`, `refresh` и объявление ежедневного задания в `daily_quest` |
| POST | `/api/auth/refresh/` | Получить новый `access`, передав `refresh` |
| GET | `/api/profiles/<username>/` | Имя, ссылка на аватар и описание игрока |
| GET, PATCH | `/api/profile/me/` | Посмотреть или изменить свой аватар, описание и дату рождения |
| PUT | `/api/saves/<uuid>/` | Сохранить игру. При завершении получить прогресс задания и поздравление, если цель достигнута |
| GET | `/api/saves/latest/` | Загрузить собственное последнее сохранение |
| GET | `/api/leaderboard/` | Получить рейтинг с фильтрами `difficulty`, `date_from`, `date_to` |
| GET | `/api/achievements/` | Получить свои достижения |
| GET | `/api/daily-quest/` | Получить цель дня и свой прогресс |

Даты передаются в формате `ГГГГ-ММ-ДД`. Сложность принимает значения `easy`, `normal` и `hard`. Рейтинг и достижения возвращаются страницами в поле `results`. Дату рождения видят владелец профиля и администратор.

Фронтенд создаёт UUID один раз на новую игру, например через `crypto.randomUUID()`, и использует тот же UUID при каждом сохранении этой игры. API проверяет типы и диапазоны значений. Очки передаёт браузерная игра, поэтому в этой учебной версии игрок может отправить собственное значение очков.

### Ежедневное задание в игровом клиенте

Тип задания меняется по календарю. В один день нужно набрать 1500 очков, в другой — завершить две игры, в третий — завершить игру на сложном уровне. День определяется по часовому поясу проекта. Логин и `GET /api/daily-quest/` возвращают текущие цель, прогресс и `message`. Клиент может сразу показать это сообщение игроку.

В ответе на первое завершение каждой игры приходит обновлённый `daily_quest`. Если цель достигнута именно этой игрой, `daily_quest.just_completed` равен `true`, а `daily_quest.message` содержит поздравление. Повтор того же сохранения не выдаёт поздравление повторно. Игрок может в любой момент запросить текущий статус через `GET /api/daily-quest/`.

## Сценарий для защиты

Вставьте блок в PowerShell. Он создаст игрока, покажет объявление после входа, сохранит и загрузит незавершённую игру, затем выполнит сегодняшнее задание и покажет поздравление.

```powershell
$api = 'http://127.0.0.1:8000/api'
$player = 'pilot-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$account = @{ username = $player; password = 'Planet-route-797!' } | ConvertTo-Json
Invoke-RestMethod "$api/auth/register/" -Method Post -ContentType 'application/json' -Body $account
$tokens = Invoke-RestMethod "$api/auth/login/" -Method Post -ContentType 'application/json' -Body $account
$tokens.daily_quest.message
$headers = @{ Authorization = "Bearer $($tokens.access)" }
$run = [guid]::NewGuid()
$save = @{
    difficulty = 'normal'
    game_state = @{ coins = 4; checkpoint = 'bridge' }
    score = 2400
    level = 2
    time_played = 45
    is_completed = $false
}
if ($tokens.daily_quest.kind -eq 'hard_game') {
    $save.difficulty = 'hard'
}
Invoke-RestMethod "$api/saves/$run/" -Method Put -Headers $headers -ContentType 'application/json' -Body ($save | ConvertTo-Json)
Invoke-RestMethod "$api/saves/latest/" -Headers $headers
$save.is_completed = $true
$finished = Invoke-RestMethod "$api/saves/$run/" -Method Put -Headers $headers -ContentType 'application/json' -Body ($save | ConvertTo-Json)
if ($tokens.daily_quest.kind -eq 'games') {
    $finished.daily_quest | Format-List | Out-Host
    $run = [guid]::NewGuid()
    $finished = Invoke-RestMethod "$api/saves/$run/" -Method Put -Headers $headers -ContentType 'application/json' -Body ($save | ConvertTo-Json)
}
Write-Host $finished.daily_quest.message
$finished.daily_quest | Format-List | Out-Host
(Invoke-RestMethod "$api/leaderboard/?difficulty=$($save.difficulty)").results
(Invoke-RestMethod "$api/achievements/" -Headers $headers).results
Invoke-RestMethod "$api/daily-quest/" -Headers $headers
```

На защите можно объяснить проект по четырём шагам.

1. Django хранит хеш пароля. При регистрации создаются стандартный `User` и связанный с ним `UserProfile`. Все модели приложения наследуют даты создания и изменения от абстрактного `TimeStampedModel`.
2. DRF проверяет JWT и переданные данные. Сервер берёт владельца сохранения из токена. `GameSession` хранит очки, уровень, длительность и состояние в JSON.
3. При завершении игры в одной транзакции появляются результат в `Leaderboard` и достижение «Первая игра», если игрок его ещё не получил. Повтор того же запроса не добавляет новый результат. В БД хранится место на момент добавления в своей сложности. API пересчитывает места после применения фильтров. Равные очки дают одинаковое место.
4. При входе игрок получает объявление о задании дня. При завершении игры сервер проверяет прогресс до и после записи результата. Если эта игра закрыла цель, в ответе сразу приходит поздравление. Запросы к PostgreSQL идут через Django ORM, а Django Admin экранирует пользовательский текст.

В админке откройте **Игра → Игровые сессии**. Отметьте нужные строки, выберите **Выгрузить выбранные сессии в XLSX**, затем отметьте столбцы и скачайте файл. В разделе **Назначенные достижения** можно вручную выдать выбранное достижение. В **Профилях** можно отредактировать описание или ссылку на аватар. В разделе **Пользователи** доступны деактивация аккаунта и смена пароля по ссылке на странице редактирования.

## Проверки

```powershell
docker compose exec web python manage.py test
docker compose exec web python manage.py makemigrations --check --dry-run
git log --oneline
```

Команда `python manage.py test` использует встроенный запуск тестов Django. Тесты лежат в папке [tests/](tests/), выполняются на отдельной базе PostgreSQL и не меняют данные игроков. Для запуска одной группы можно указать модуль, например `docker compose exec web python manage.py test tests.test_models`.

[Чек-лист ручной проверки и отчёт о покрытии](TESTING.md).
