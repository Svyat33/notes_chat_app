"""
Django settings — notes_chat_app

Крок 5 (автентифікація і безпека) додає:
  + password reset/change flows   → EMAIL_BACKEND (console), /accounts/password_*/
  + security settings block       → SESSION_COOKIE_HTTPONLY, X_FRAME_OPTIONS, ...
  + Group-based sharing           → Django built-in Group model used in Note/ShoppingList
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from .db_url import parse_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"

# SECRET_KEY береться тільки з оточення. Fallback існує лише для локальної
# розробки (DEBUG=1): застосунок, який мовчки стартує в production з відомим
# усім ключем із репозиторію, — це не застосунок, а відкрита брама.
SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "django-insecure-dev-only-key-do-not-use-in-production"
    else:
        raise ImproperlyConfigured(
            "SECRET_KEY не встановлено. Задай SECRET_KEY у середовищі "
            "(або увімкни DJANGO_DEBUG=1 тільки для локальної розробки)."
        )

# ALLOWED_HOSTS — явний список з оточення, а не ['*'].
# '*' вимикає перевірку Host-заголовка і відкриває host header injection.
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get(
        "DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1"
    ).split(",")
    if host.strip()
]

# CSRF_TRUSTED_ORIGINS — дозволені origins для HTTPS POST-запитів.
# Потрібно коли запити йдуть через зворотній проксі (ngrok, nginx) по HTTPS:
# Origin header містить https://your-domain.ngrok-free.app, Django перевіряє
# чи є він у цьому списку. Без цього → 403 CSRF помилка.
_ngrok_domain = os.environ.get('NGROK_DOMAIN', '')
_extra_csrf_origins = [
    origin.strip()
    for origin in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
CSRF_TRUSTED_ORIGINS = _extra_csrf_origins
if _ngrok_domain:
    CSRF_TRUSTED_ORIGINS.append(f'https://{_ngrok_domain}')

INSTALLED_APPS = [
    # ── daphne ПЕРШИМ — перевизначає runserver щоб він запускався через ASGI.
    # Без цього python manage.py runserver використовує WSGI і WebSocket не працює.
    # pip install daphne>=4.0
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # ── Crispy Forms ────────────────────────────────────────────────────────────
    "crispy_forms",       # core: FormHelper, Layout objects
    "crispy_bootstrap5",  # Bootstrap5 template pack
    # ── Debug Toolbar НЕ тут: він додається нижче, тільки коли DEBUG=1 ─────────
    # ── Django Channels (WebSocket) ──────────────────────────────────────────────
    # Потрібно оголосити ДО notes_app — Channels перевизначає Django ASGI handler.
    # pip install channels>=4.0
    "channels",
    # ── Django REST Framework (REST API /api/notes/) ─────────────────────────────
    # pip install djangorestframework>=3.16 — див. notes_app/api.py
    "rest_framework",
    # ── Our app ──────────────────────────────────────────────────────────────────
    "notes_app",
]

# Debug Toolbar існує тільки в режимі розробки: у production його панелі
# показують SQL, settings і стек — тобто карту застосунку для атакуючого.
if DEBUG:
    INSTALLED_APPS.append("debug_toolbar")

# ── Crispy Forms Config ──────────────────────────────────────────────────────────
# Tells crispy-forms which HTML/CSS to generate
CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"
CRISPY_TEMPLATE_PACK = "bootstrap5"

MIDDLEWARE = [
    # SecurityMiddleware ПОВИНЕН бути першим — він відповідає за HTTPS redirect
    # і HSTS headers. Якщо стоїть не першим, ці заголовки не застосовуються
    # до відповідей від попередніх middleware (наприклад, debug traceback).
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

if DEBUG:
    # DebugExceptionMiddleware повертає HTML з traceback у відповідь на 500.
    # Прийнятно лише в режимі DEBUG — в production розкриває внутрішній стек.
    MIDDLEWARE.insert(0, "notes_project.middleware.DebugExceptionMiddleware")
    # Debug Toolbar middleware — теж тільки DEBUG (див. INSTALLED_APPS вище).
    MIDDLEWARE.insert(2, "debug_toolbar.middleware.DebugToolbarMiddleware")

INTERNAL_IPS = ["127.0.0.1"]

ROOT_URLCONF = "notes_project.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # ── DIRS: project-level templates (base.html, layouts/, components/) ──
        # Without this, {% extends 'layouts/dashboard.html' %} would fail!
        # APP_DIRS only searches <app>/templates/, not project root templates/
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,   # also searches notes_app/templates/notes_app/
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                # Sidebar: notebooks + tags available in every template
                "notes_app.context_processors.sidebar_context",
            ],
        },
    },
]

WSGI_APPLICATION = "notes_project.wsgi.application"
ASGI_APPLICATION = "notes_project.asgi.application"

# ── WSGI vs ASGI ─────────────────────────────────────────────────────────────
# Цей проєкт налаштований для WSGI (wsgi.py), але також має asgi.py.
#
# WSGI (Web Server Gateway Interface):
#   python manage.py runserver  ← використовує WSGI автоматично
#   Синхронний. Один потік на запит.
#
# ASGI (Asynchronous Server Gateway Interface):
#   uvicorn notes_project.asgi:application --reload --port 8001
#   Асинхронний. Один event loop обслуговує N запитів.
#   Потрібен для того щоб async views отримали реальну перевагу.
#
# Для навчального порівняння запустіть обидва сервери одночасно:
#   Terminal 1: python manage.py runserver          → http://127.0.0.1:8000
#   Terminal 2: uvicorn ... --port 8001             → http://127.0.0.1:8001

# ── Messages → Bootstrap alert variants ─────────────────────────────────────────
from django.contrib.messages import constants as messages_constants
MESSAGE_TAGS = {
    messages_constants.DEBUG:   'secondary',
    messages_constants.INFO:    'info',
    messages_constants.SUCCESS: 'success',
    messages_constants.WARNING: 'warning',
    messages_constants.ERROR:   'danger',
}

_DATABASE_URL = os.environ.get("DATABASE_URL")
if not _DATABASE_URL:
    raise ImproperlyConfigured(
        "DATABASE_URL не встановлено. Запускай через docker compose "
        "або задай DATABASE_URL, наприклад "
        "postgres://user:password@localhost:5432/notes_db"
    )

# Розбір URL — не regex, а стандартний urllib.parse (див. notes_project/db_url.py).
# Regex тут мовчки спотворював пароль зі спецсимволами і не розумів схему
# postgresql://, яку віддають більшість хостингів.
DATABASES = {"default": parse_database_url(_DATABASE_URL)}
# CONN_MAX_AGE = 0: вимикаємо persistent DB connections.
# В async-режимі одне з'єднання може бути використане одночасно
# кількома coroutines, що призводить до race conditions.
DATABASES["default"]["CONN_MAX_AGE"] = 0

# ── Channel Layers (Django Channels pub/sub) ──────────────────────────────────
#
# ЩО ТАКЕ CHANNEL LAYER?
# ──────────────────────
# Channel layer — механізм передачі повідомлень між Consumers.
# Коли один Consumer отримує повідомлення від браузера, він хоче
# доставити його ВСІМ іншим учасникам чату. Channel layer — це "шина".
#
# Як це працює (схема):
#
#   Consumer A (Viktor)             Consumer B (Оля)
#       │                               │
#       │ receive("Привіт!")            │
#       │                               │
#       ▼                               ▼
#   channel_layer.group_send(     channel_layer → chat_message()
#     "chat_group_7",                   │
#     {"type": "chat_message",          │ send("Привіт!")
#      "content": "Привіт!"}            │
#   )                              Браузер Олі бачить "Привіт!"
#
# Всі Consumers підписані на одну "групу" (chat_group_7).
# group_send() доставляє повідомлення ВСІМ підписаним.
#
# InMemoryChannelLayer:
#   - Зберігає повідомлення в RAM поточного процесу
#   - НЕ потребує Redis або зовнішніх сервісів (ідеально для навчання)
#   - ТІЛЬКИ для одного процесу — не працює з кількома workers
#
# В production замінити на RedisChannelLayer:
#   pip install channels-redis
#   CHANNEL_LAYERS = {"default": {
#       "BACKEND": "channels_redis.core.RedisChannelLayer",
#       "CONFIG": {"hosts": [("127.0.0.1", 6379)]},
#   }}
# ── Channel Layers (Django Channels pub/sub) ──────────────────────────────────
#
# Якщо є REDIS_URL (Docker / production) → RedisChannelLayer:
#   pip install channels-redis
#   Підтримує кілька uvicorn воркерів — повідомлення між процесами проходять через Redis.
#
# Якщо REDIS_URL не встановлено (локально без Docker) → InMemoryChannelLayer:
#   Зберігає повідомлення в RAM поточного процесу.
#   НЕ потребує Redis, але ТІЛЬКИ для одного процесу.
_REDIS_URL = os.environ.get("REDIS_URL")
if _REDIS_URL:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {
                "hosts": [{
                    "address": _REDIS_URL,
                    # socket_timeout=None: без обмеження на читання.
                    # channels_redis викликає bzpopmin з brpop_timeout=5 сек.
                    # Якщо socket_timeout <= 5 → client-side timeout спрацьовує
                    # раніше за server-side → TimeoutError при idle WS з'єднаннях.
                    "socket_timeout": None,
                    "socket_connect_timeout": 5,
                    # health_check_interval=30: Redis пінгує кожні 30 сек,
                    # виявляє і відновлює обірвані з'єднання (idle WS → stale TCP).
                    "health_check_interval": 30,
                }],
            },
        }
    }
else:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "uk"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# ── Static files ─────────────────────────────────────────────────────────────────
STATIC_URL = "/static/"
# STATICFILES_DIRS: project-level static/ (custom CSS overrides)
# notes_app/static/ is found automatically via APP_DIRS
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Auth redirects
LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/notes/"
LOGOUT_REDIRECT_URL = "/accounts/login/"

# ── Email (password reset) ────────────────────────────────────────────────────
# console → лист виводиться в термінал, не надсилається реально.
# В production: django.core.mail.backends.smtp.EmailBackend + SMTP config.
EMAIL_BACKEND = os.environ.get(
    "EMAIL_BACKEND",
    "django.core.mail.backends.console.EmailBackend",
)
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "noreply@notes.local")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "25"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "0") == "1"
EMAIL_USE_SSL = os.environ.get("EMAIL_USE_SSL", "0") == "1"

# ── Web Security ──────────────────────────────────────────────────────────────
# AuthenticationMiddleware: JS не може прочитати session cookie через document.cookie
SESSION_COOKIE_HTTPONLY = True

# CSRF cookie читається JS (потрібно для fetch/axios з CSRF header).
# Якщо не використовуєш JS fetch — постав True для строгого захисту.
CSRF_COOKIE_HTTPONLY = False

# SameSite=Lax: cookie надсилається тільки з того самого сайту.
# Захищає від CSRF-атак через cross-site форми.
SESSION_COOKIE_SAMESITE = "Lax"

USE_X_FORWARDED_HOST = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# X-Frame-Options: браузер блокує вставку сторінки в <iframe>.
# Захищає від clickjacking-атак.
X_FRAME_OPTIONS = "DENY"

# Content-Type sniffing: браузер не вгадує тип файлу, якщо сервер не вказав.
# Захищає від XSS через завантажені файли.
SECURE_CONTENT_TYPE_NOSNIFF = True

# ── Production HTTPS (розкоментувати на сервері з SSL) ───────────────────────
# SESSION_COOKIE_SECURE = True    # cookie тільки через HTTPS
# CSRF_COOKIE_SECURE = True       # CSRF cookie тільки через HTTPS
# SECURE_SSL_REDIRECT = True      # HTTP → 301 → HTTPS
# SECURE_HSTS_SECONDS = 31536000  # браузер запам'ятовує HTTPS на 1 рік

# ── Celery ────────────────────────────────────────────────────────────────────
# Брокер і result backend — той самий Redis що й для Channels (різні DB-номери).
# Redis DB 0: Channels channel layer.
# Redis DB 1: Celery broker + result backend.
_CELERY_REDIS = _REDIS_URL.replace("/0", "/1") if _REDIS_URL else "redis://localhost:6379/1"

CELERY_BROKER_URL = _CELERY_REDIS
CELERY_RESULT_BACKEND = _CELERY_REDIS
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_ALWAYS_EAGER = os.environ.get("CELERY_TASK_ALWAYS_EAGER", "0") == "1"
CELERY_TASK_EAGER_PROPAGATES = True

# Celery Beat — розклад задач.
# send_reminder_notifications запускається кожні 60 секунд.
CELERY_BEAT_SCHEDULE = {
    "send-reminders-every-minute": {
        "task": "notes_app.tasks.send_reminder_notifications",
        "schedule": 60.0,
    },
}


# ── Django REST Framework ─────────────────────────────────────────────────────────
# REST API нотаток: notes_app/api.py, маршрути /api/ у notes_project/urls.py.
# SessionAuthentication — той самий вхід, що й у HTML-частині (/accounts/login/);
# для браузерного JS потрібен CSRF-токен у заголовку X-CSRFToken.
# IsAuthenticated — API лише для користувачів, що увійшли; доступ до конкретних
# нотаток обмежують selectors (власник або група), тому чужа нотатка → 404.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
}
