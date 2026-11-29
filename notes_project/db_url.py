"""
db_url.py — розбір DATABASE_URL у Django DATABASES-конфіг.

Чому не regex? Бо URL — це не «рядок, схожий на шаблон», а формат зі своїми
правилами: percent-encoding, пароль із символами @ : / ?, схема
postgresql:// поруч із postgres://, необов'язковий порт. Для цього формату
в стандартній бібліотеці вже є готовий парсер — urllib.parse.urlparse.
Він знає ці правила, regex — ні.

Що було з regex-версією (перевірено тестами в notes_app/tests/test_db_url.py):
  - схема postgresql:// не збігалася взагалі → AttributeError на None.group();
  - пароль із '@' всередині мовчки рівав розбір: HOST ставав сміттям
    на кшталт 'ss@db.example.com', і застосунок падав уже на підключенні
    з помилкою, яка ні слова не каже про справжню причину;
  - percent-encoded символи (%40, %3A) лишалися як є — БД отримувала
    не той пароль, який задав користувач.
"""

from urllib.parse import parse_qsl, unquote, urlparse

SUPPORTED_SCHEMES = ("postgres", "postgresql")


def parse_database_url(url: str) -> dict:
    """
    Перетворює postgres URL на dict для Django DATABASES.

    Приймає:
        postgres://user:password@host:5432/dbname
        postgresql://user:p%40ss%3Aword@host/dbname   (порт за замовчуванням)

    Повертає dict з ключами ENGINE, NAME, USER, PASSWORD, HOST, PORT
    і, за наявності query-параметрів у URL, OPTIONS.

    Кидає ValueError із людським поясненням, якщо URL невалідний,
    замість AttributeError десь у глибині settings.
    """
    parsed = urlparse(url)

    if parsed.scheme not in SUPPORTED_SCHEMES:
        raise ValueError(
            f"DATABASE_URL: непідтримувана схема {parsed.scheme!r}. "
            f"Очікується postgres:// або postgresql://"
        )
    if not parsed.hostname:
        raise ValueError("DATABASE_URL: не вказано хост бази даних.")
    name = parsed.path.lstrip("/")
    if not name:
        raise ValueError("DATABASE_URL: не вказано ім'я бази даних.")

    config = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(name),
        # urlparse сам розбирає userinfo і віддає percent-encoded значення
        # закодованими — тому unquote обов'язковий і для логіна, і для пароля.
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname,
        "PORT": parsed.port or 5432,
    }

    # Query-параметри (?sslmode=require&connect_timeout=10) — у OPTIONS,
    # саме так їх чекає psycopg. connect_timeout має бути int.
    options = dict(parse_qsl(parsed.query))
    if options:
        if "connect_timeout" in options:
            options["connect_timeout"] = int(options["connect_timeout"])
        config["OPTIONS"] = options

    return config
