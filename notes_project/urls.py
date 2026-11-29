from django.conf import settings
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path, include
from rest_framework.routers import DefaultRouter

from notes_app.api import NoteViewSet

# REST API: /api/notes/, /api/notes/<id>/, /api/notes/<id>/pin/ (див. notes_app/api.py)
router = DefaultRouter()
router.register("notes", NoteViewSet, basename="api-note")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include(router.urls)),
    # Django built-in auth: login, logout, password change
    path("accounts/", include("django.contrib.auth.urls")),
    path("", include("notes_app.urls", namespace="notes_app")),
]

# Debug Toolbar — тільки в DEBUG, і імпорт теж тільки тут: якщо застосунку
# немає в INSTALLED_APPS, імпорт його моделей валить навіть manage.py check
# (RuntimeError: модель без app_label). Це пара до settings.py, де toolbar
# додається в INSTALLED_APPS/MIDDLEWARE лише за DEBUG.
if settings.DEBUG:
    from debug_toolbar.toolbar import debug_toolbar_urls

    urlpatterns += debug_toolbar_urls()
