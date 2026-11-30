"""
test_db_url.py — тести розбору DATABASE_URL.

Історія питання: settings.py розбирав DATABASE_URL регулярним виразом:

    re.match(r"postgres://([^:]+):([^@]+)@([^:]+):(\\d+)/(.+)", url)

Цей файл показує наживо, що той regex робить із реальними URL, які
віддають хостинги, і що натомість робить стандартний urllib.parse
(notes_project/db_url.py). URL — стандартний формат, для нього вже є
стандартний парсер; писати свій на regex — значить заново відкрити
percent-encoding, схеми postgresql:// і паролі зі спецсимволами.
"""

import re
import unittest

from notes_project.db_url import parse_database_url

OLD_PATTERN = r"postgres://([^:]+):([^@]+)@([^:]+):(\d+)/(.+)"


class OldRegexBreaksTest(unittest.TestCase):
    """Демонстрація: ось чому regex-версія не мала права на життя."""

    def test_old_regex_rejects_postgresql_scheme(self):
        # Heroku/Railway/Neon часто віддають саме postgresql://
        m = re.match(OLD_PATTERN, "postgresql://u:p@db.example.com:5432/notes")
        self.assertIsNone(m)  # далі в старому коді: None.group(5) → AttributeError

    def test_old_regex_silently_corrupts_password_with_at(self):
        # Пароль p@ss: regex не падає — він мовчки ріже розбір не там.
        m = re.match(OLD_PATTERN, "postgres://user:p@ss@db.example.com:5432/notes")
        self.assertIsNotNone(m)
        host = m.group(3)
        self.assertNotEqual(host, "db.example.com")  # HOST = сміття, не хост

    def test_old_regex_keeps_percent_encoding_in_password(self):
        m = re.match(OLD_PATTERN, "postgres://user:p%40ss@db.example.com:5432/notes")
        self.assertEqual(m.group(2), "p%40ss")  # БД отримає не той пароль


class ParseDatabaseUrlTest(unittest.TestCase):
    """Новий парсер на тих самих вхідних даних."""

    def test_basic_postgres_url(self):
        cfg = parse_database_url("postgres://user:pass@db.example.com:5432/notes")
        self.assertEqual(cfg["NAME"], "notes")
        self.assertEqual(cfg["USER"], "user")
        self.assertEqual(cfg["PASSWORD"], "pass")
        self.assertEqual(cfg["HOST"], "db.example.com")
        self.assertEqual(cfg["PORT"], 5432)

    def test_postgresql_scheme(self):
        cfg = parse_database_url("postgresql://u:p@db.example.com:5432/notes")
        self.assertEqual(cfg["HOST"], "db.example.com")
        self.assertEqual(cfg["NAME"], "notes")

    def test_password_with_at_and_colon(self):
        cfg = parse_database_url("postgres://user:p@ss:w0rd@db.example.com:5432/notes")
        self.assertEqual(cfg["PASSWORD"], "p@ss:w0rd")
        self.assertEqual(cfg["HOST"], "db.example.com")

    def test_percent_encoded_password_is_decoded(self):
        cfg = parse_database_url("postgres://user:p%40ss%3Aw0rd@db.example.com:5432/notes")
        self.assertEqual(cfg["PASSWORD"], "p@ss:w0rd")

    def test_default_port(self):
        cfg = parse_database_url("postgres://user:pass@db.example.com/notes")
        self.assertEqual(cfg["PORT"], 5432)

    def test_query_params_become_options(self):
        cfg = parse_database_url(
            "postgres://user:pass@db.example.com:5432/notes?sslmode=require"
        )
        self.assertEqual(cfg["OPTIONS"], {"sslmode": "require"})

    def test_wrong_scheme_raises_clear_error(self):
        with self.assertRaises(ValueError):
            parse_database_url("mysql://user:pass@db.example.com:3306/notes")

    def test_missing_host_raises_clear_error(self):
        with self.assertRaises(ValueError):
            parse_database_url("postgres://user:pass@/notes")


if __name__ == "__main__":
    unittest.main()
