from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config.settings import postgres_database


class PostgresDatabaseUrlTests(SimpleTestCase):
    def test_preserves_tls_and_libpq_parameters(self):
        config = postgres_database(
            "postgresql://tesista:p%40ss%3Aword@db.example:5432/tesis%20prueba"
            "?sslmode=verify-full&sslrootcert=%2Frun%2Fsecrets%2Fca.pem"
            "&channel_binding=require&connect_timeout=7"
            "&application_name=tesismcp%20g1"
        )

        self.assertEqual(config["NAME"], "tesis prueba")
        self.assertEqual(config["USER"], "tesista")
        self.assertEqual(config["PASSWORD"], "p@ss:word")
        self.assertEqual(config["HOST"], "db.example")
        self.assertEqual(config["PORT"], 5432)
        self.assertEqual(config["CONN_MAX_AGE"], 0)
        self.assertEqual(config["OPTIONS"], {
            "sslmode": "verify-full",
            "sslrootcert": "/run/secrets/ca.pem",
            "channel_binding": "require",
            "connect_timeout": "7",
            "application_name": "tesismcp g1",
        })

    def test_keeps_local_defaults_when_query_is_absent(self):
        config = postgres_database("postgres://tesismcp:local@127.0.0.1/tesismcp")

        self.assertEqual(config["CONN_MAX_AGE"], 0)
        self.assertFalse(config["CONN_HEALTH_CHECKS"])
        self.assertNotIn("OPTIONS", config)

    def test_accepts_django_connection_lifetime_parameters(self):
        config = postgres_database(
            "postgresql://tesismcp:secret@db.example/tesis"
            "?conn_max_age=45&conn_health_checks=true"
        )

        self.assertEqual(config["CONN_MAX_AGE"], 45)
        self.assertTrue(config["CONN_HEALTH_CHECKS"])

    def test_rejects_unknown_or_duplicate_parameters_instead_of_silently_ignoring_them(self):
        for url in (
            "postgresql://u:p@db.example/tesis?sslmode=verify-full&sslmod=require",
            "postgresql://u:p@db.example/tesis?sslmode=require&sslmode=verify-full",
            "postgresql://u:p@db.example/tesis?connect_timeuot=5",
        ):
            with self.subTest(url=url), self.assertRaises(ImproperlyConfigured):
                postgres_database(url)

    def test_rejects_invalid_tls_mode_lifetime_boolean_and_port(self):
        urls = (
            "postgresql://u:p@db.example/tesis?sslmode=plaintext",
            "postgresql://u:p@db.example/tesis?conn_max_age=-1",
            "postgresql://u:p@db.example/tesis?conn_health_checks=maybe",
            "postgresql://u:p@db.example:abc/tesis",
        )
        for url in urls:
            with self.subTest(url=url), self.assertRaises(ImproperlyConfigured):
                postgres_database(url)
