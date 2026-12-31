"""The secrets guard on its own: every credential format it knows, the phrasings that introduce
one, and the prose it must leave alone.

Synthetic keys are assembled from parts so that the secret scanners of code hosts do not take this
file for a leak.
"""

import time

import pytest

from polanon import Anonymizer
from polanon.guards.secrets import SecretsGuard
from polanon.types import merge_spans

BODY = "Xq7vR2mK9pL4tW8nB3cF6hJ1dS5gA0zE"
DASHED = BODY + "-YuIo_PaQwErTy7UiOpAsDf"


def masked(text: str) -> list[str]:
    spans = merge_spans(SecretsGuard().detect(text, {"SECRET"}), text)
    return [text[s.start : s.end] for s in spans]


@pytest.mark.parametrize(
    "key",
    [
        "sk-" + "ant-api03-" + DASHED,
        "sk-" + "or-v1-" + DASHED,
        "sk-" + BODY + "abcdEFGH12345678",  # a legacy OpenAI key
        "sk-" + "proj-" + DASHED,
        "sk-" + "svcacct-" + DASHED,
        "sk-" + "admin-" + DASHED,
        "sk_" + "live_" + BODY[:24],
        "rk_" + "test_" + BODY[:24],
        "ghp" + "_" + BODY + "abcd",
        "github" + "_pat_11AXq7vR2mK9_" + BODY,
        "glpat" + "-" + BODY[:20],
        "xoxb" + "-1234567890-" + BODY,
        "https://hooks.slack.com/services/" + "T0000000/B0000000/" + BODY[:24],
        "AKIA" + "IOSFODNN7EXAMPLE",
        "AIza" + BODY + "abc",
        "eyJhbGciOiJIUzI1NiJ9." + "eyJzdWIiOiIxIn0." + "dBjftJeZ4CVPmB92K27uhbUJU1p1r_wW1",
    ],
)
def test_key_is_masked_whole_when_written_in_running_text(key):
    text = f"Mój klucz to {key}, nie udostępniaj."
    assert masked(text) == [key]


PEM_BODY = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASC\nAmEwggJdAgEAAoGBAKj34GkxFhD90vcN"


@pytest.mark.parametrize(
    ("begin", "end"),
    [
        ("-----BEGIN PRIVATE KEY-----", "-----END PRIVATE KEY-----"),
        ("-----BEGIN RSA PRIVATE KEY-----", "-----END RSA PRIVATE KEY-----"),
        ("-----BEGIN EC PRIVATE KEY-----", "-----END EC PRIVATE KEY-----"),
        ("-----BEGIN OPENSSH PRIVATE KEY-----", "-----END OPENSSH PRIVATE KEY-----"),
        ("-----BEGIN ENCRYPTED PRIVATE KEY-----", "-----END ENCRYPTED PRIVATE KEY-----"),
        ("-----BEGIN PGP PRIVATE KEY BLOCK-----\n", "=AbCd\n-----END PGP PRIVATE KEY BLOCK-----"),
    ],
)
def test_private_key_block_is_masked_whole_for_every_header(begin, end):
    block = f"{begin}\n{PEM_BODY}\n{end}"
    assert masked(f"Klucz serwera:\n{block}\nDzięki!") == [block]


def test_private_key_body_is_masked_when_the_end_line_is_missing():
    """A key cut off while pasting still leaks its body; the masked part stops before the prose."""
    key = f"-----BEGIN OPENSSH PRIVATE KEY-----\n{PEM_BODY}"
    assert masked(f"Wklejam klucz:\n{key}\n...\nDzięki, ąę!") == [key]


def test_private_key_match_stays_linear_when_headers_repeat_without_an_end():
    started = time.perf_counter()
    SecretsGuard().detect("-----BEGIN RSA PRIVATE KEY-----\n" * 5000, {"SECRET"})
    assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize(
    ("text", "password"),
    [
        ("DATABASE_URL=postgres://app:S3cretPass@db:5432/app", "S3cretPass"),
        ("Połącz się: postgresql://admin:S3cretPass@localhost/crm", "S3cretPass"),
        ("mysql://root:toor1234@10.0.0.5:3306/app", "toor1234"),
        ("REDIS_URL=redis://:Pa55word@cache:6379/0", "Pa55word"),
        ("amqp://guest:Gu3stPass@rabbitmq:5672/", "Gu3stPass"),
    ],
)
def test_password_in_a_connection_url_is_masked_whatever_the_host(text, password):
    assert masked(text) == [password]


@pytest.mark.parametrize(
    ("text", "token"),
    [
        (f'curl -H "Authorization: Bearer {BODY}" https://api.example.com', BODY),
        (f"GET /api 401, header bearer {BODY[:20]}", BODY[:20]),
        (
            "curl -H 'Authorization: Basic dXNlcjpTM2NyZXQ=' https://api.example.com",
            "dXNlcjpTM2NyZXQ=",
        ),
    ],
)
def test_token_in_an_authorization_header_is_masked(text, token):
    assert masked(text) == [token]


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("Hasło do Wi-Fi: Zima2026!", "Zima2026!"),
        ("Hasło do poczty: Zima2026!", "Zima2026!"),
        ("Hasło to Zima2026!", "Zima2026!"),
        ("Twoje hasło to: Zima2026!", "Zima2026!"),
        ("Kod dostępu: 9f2a11bc", "9f2a11bc"),
        ("PIN: 123456 do bramki", "123456"),
        ("Klient podał PIN 4321 do karty.", "4321"),
        ("PIN do karty: 4321", "4321"),
    ],
)
def test_credential_is_masked_when_introduced_by_an_everyday_phrase(text, secret):
    assert masked(text) == [secret]


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("Hasło administratora: Zima2025!Lod", "Zima2025!Lod"),
        ("hasło użytkownika admin: Zima2025!Lod", "Zima2025!Lod"),
        ("Hasło do panelu klienta: Zima2025!Lod", "Zima2025!Lod"),
        ("PIN karty firmowej: 4321", "4321"),
    ],
)
def test_a_password_named_by_one_or_two_words_before_the_colon_is_masked(text, secret):
    """Only "do", "dla" or "od" and one word could stand there, so the value went out in clear."""
    assert masked(text) == [secret]


@pytest.mark.parametrize(
    "text",
    [
        "Hasło administratora zostało zmienione.",
        "Hasło administratora wygasa w piątek, szczegóły: w mailu",
        "Hasło administratora: zmienione wczoraj przez dział IT.",
        "Hasło ważne do: 2026-05-31",
        "Hasło zmieniono o: 14:30",
        "Hasło użytkownika\nadmin: Zima2025!Lod",
    ],
)
def test_words_after_a_named_password_stay_when_they_are_not_a_password(text):
    """With words before the colon the label is less certain, so the value must look like one."""
    assert masked(text) == []


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("password = 'correct horse battery 7'", "correct horse battery 7"),
        ('DB_PASSWORD="Ala ma kota 2026"', "Ala ma kota 2026"),
        ('hasło: "Zima 2026!"', "Zima 2026!"),
    ],
)
def test_quoted_passphrase_is_masked_whole_when_it_contains_spaces(text, secret):
    assert masked(text) == [secret]


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("Nowe hasło: Zima2026.", "Zima2026"),
        ("hasło: Tajne123!. Proszę zmienić.", "Tajne123!"),
        ("password=Zima2026) i potem", "Zima2026"),
        ("hasło Zima2026! (tymczasowe)", "Zima2026!"),
        ("hasło: S3cret.Pass", "S3cret.Pass"),  # a dot inside the value stays in it
    ],
)
def test_password_value_stops_before_punctuation_that_closes_the_sentence(text, secret):
    assert masked(text) == [secret]


async def test_password_is_masked_again_when_repeated_after_a_full_stop():
    """The value used to carry the full stop, so the bare repeat matched nothing and went out."""
    text = "Nowe hasło: Zima2026. Jeśli Zima2026 nie działa, zadzwoń."
    result = await Anonymizer([SecretsGuard()]).anonymize(text)
    assert result.anonymized == "Nowe hasło: <SEKRET_1>. Jeśli <SEKRET_1> nie działa, zadzwoń."


@pytest.mark.parametrize(
    "text",
    [
        "Klucz do sukcesu: ciężka praca i regularność.",
        "Hasło zostało zmienione, PIN również.",
        "Ten pin 12 w złączu jest uszkodzony.",
        "Bearer instruments and bearer responsibilities are described in chapter 3.",
        "Zobacz https://example.com:8443/panel albo http://host/a@b, port 8443.",
        "token: nie wiem, sprawdź w konfiguracji",
    ],
)
def test_prose_is_left_alone_when_it_only_mentions_credentials(text):
    assert masked(text) == []


def test_nothing_is_reported_when_secrets_are_disabled():
    assert SecretsGuard().detect("hasło: Zima2026!", {"EMAIL"}) == []


def _secrets(text):
    return [text[s.start : s.end] for s in SecretsGuard().detect(text, {"SECRET"})]


@pytest.mark.parametrize(
    ("line", "secret"),
    [
        ("SECRET_KEY = 'django-insecure-x7#k2'", "django-insecure-x7#k2"),
        ("secret_key: s3cr3t-value", "s3cr3t-value"),
        ("APP_KEY=base64:Zm9vYmFyYmF6", "base64:Zm9vYmFyYmF6"),
        ("STRIPE_KEY=rk_9f8e7d6c", "rk_9f8e7d6c"),
        ("DB_PASS=Zima2026!", "Zima2026!"),
        ("SMTP_PASS: haslo123", "haslo123"),
    ],
)
def test_settings_and_env_secrets_named_key_or_pass_are_masked(line, secret):
    """SECRET_KEY, *_KEY and *_PASS were not labels, so pasted settings went out in clear."""
    assert secret in _secrets(line)


@pytest.mark.parametrize(
    "text", ["monkey: banana-split", "keyboard: logitech-mx", "bypass: true-ish", "key: value-1"]
)
def test_key_and_pass_alone_or_inside_a_word_are_not_labels(text):
    assert _secrets(text) == []


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("password: ab,cdef1 i dalej", "ab,cdef1"),
        ("hasło=x;y-z-2026, a reszta", "x;y-z-2026"),
        ("DB_PASSWORD=Qw,er;ty12;", "Qw,er;ty12"),
    ],
)
def test_a_labelled_password_with_a_comma_or_semicolon_is_masked_whole(text, secret):
    """The bare value stopped at "," or ";", so the rest of the password was sent."""
    assert _secrets(text) == [secret]


def test_a_long_run_of_jwt_starts_is_scanned_in_linear_time():
    text = "eyJ-" * 50_000
    started = time.perf_counter()
    _secrets(text)
    assert time.perf_counter() - started < 2


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ('{"password": "Zima2026!"}', "Zima2026!"),
        ("{'haslo': 'Zima2026!'}", "Zima2026!"),
        ('{"hasło_administratora":"zimowy wieczór w górach"}', "zimowy wieczór w górach"),
        ('{"dbPassword" : "Zima2026!", "port": 5432}', "Zima2026!"),
        ("'password' => 'Zima2026!'", "Zima2026!"),
        ('{"password": 20262027}', "20262027"),
        ('{"pin": 4321}', "4321"),
        ('{"api_key": "abcd1234efgh"}', "abcd1234efgh"),
        ('{"apiKey": "abcd1234efgh"}', "abcd1234efgh"),
        ('{"client_secret":"abcd1234efgh"}', "abcd1234efgh"),
        ('{"SecretAccessKey": "wJalrXUtnFEMI/K7MDENG"}', "wJalrXUtnFEMI/K7MDENG"),
        ('{"access_token": "abcd1234efgh"}', "abcd1234efgh"),
        ('{"login": "x", "password": "Zima2026!', "Zima2026!"),  # a log cut short
    ],
)
def test_a_credential_under_a_quoted_key_is_masked(text, secret):
    assert masked(text) == [secret]


@pytest.mark.parametrize(
    "text",
    [
        '{"password": null, "token": true, "pin": false}',
        '{"password": "string", "api_key": "********", "secret": ""}',
        '{"password": "${DB_PASSWORD}", "token": "{{ token }}", "pwd": "<your-password>"}',
        '{"password_changed_at": "2026-01-05T10:00", "password_min_length": 12, "has_pin": "tak"}',
        '{"password_expires": "2026-05-31", "tokenType": "bearer-v2", "token_count": 4096}',
        '{"next_page_token": "abcd1234efgh", "pad_token": "<|endoftext|>", "max_tokens": 4096}',
        '{"primary_key": "user_id", "key": "abcd1234efgh", "keyboard": "layout-1234"}',
        "{'password': os.environ['DB_PASSWORD'], 'token': token}",
    ],
)
def test_what_only_looks_like_a_credential_under_a_quoted_key_stays(text):
    """A word taken for a password is masked in the rest of the conversation as well."""
    assert masked(text) == []


@pytest.mark.parametrize(
    ("text", "secrets"),
    [
        ('password: None, api_key: "None"', ["None"]),
        ("interface A { token: string; name: string }  password: string2026", ["string2026"]),
        ("password: string | null; secret: None2026", ["None2026"]),
        ("password = os.environ['DB_PASSWORD']  # było: hasło: Zima2026!", ["Zima2026!"]),
        ('DB_PASSWORD=os.getenv("DB")  DB_PASS=os.getenvX!', ["os.getenvX!"]),
        ("password: process.env.DB_PASSWORD, pwd: process.environment1", ["process.environment1"]),
        ("Hasło: minimum 8 znaków. Hasło: minimum8znaków", ["minimum8znaków"]),
        ("Klucz: wartość, klucz: wartość-7f3a", ["wartość-7f3a"]),
        ("Hasło administratora: os.environ['ADMIN'], hasło: kotek", ["kotek"]),
    ],
)
def test_code_and_rules_about_passwords_are_no_password_and_one_beside_them_still_is(text, secrets):
    assert masked(text) == secrets


def test_a_type_after_a_password_label_does_not_mask_the_word_in_the_rest_of_the_conversation():
    anonymizer = Anonymizer([SecretsGuard()])
    first = anonymizer.anonymize_sync("def login(password: None)")
    later = "return None if x is None else x"
    assert anonymizer.anonymize_sync(later, first.mapping).anonymized == later


@pytest.mark.parametrize(
    "text",
    [
        '{"HASŁO": "Zima2026!"}',  # "Ł" was read as a lowercase letter: "hasł", "o"
        '{"kod dostępu": "Zima2026!"}',
        '{"hasłem": "Zima2026!"}',
        '{"userpassword": "Zima2026!"}',
        '{"pass": "Zima2026!"}',
        '{"db_pass": "Zima2026!"}',
        '{"password_value": "Zima2026!"}',
        '{"apiKeyV2": "Zima2026!"}',
        '{"db:password": "Zima2026!"}',
        '{"@password": "Zima2026!"}',
        '{"password":' + " " * 60 + '"Zima2026!"}',
        '{"password": {"value": "Zima2026!"}}',
        '{"passwords": ["Zima2026!"]}',
        "{„password”: „Zima2026!”}",
        "{`password`: `Zima2026!`}",
    ],
)
def test_a_credential_under_a_quoted_key_is_masked_however_the_key_is_written(text):
    assert masked(text) == ["Zima2026!"]


def test_a_date_or_a_quote_in_a_password_does_not_leave_it_in_clear():
    assert masked('{"password": "12.03.1985"}') == ["12.03.1985"]
    assert masked('{"password": "Zi"ma2026", "a": "b"}') == ['Zi"ma2026']
    assert masked('{"passwords": ["Zima2026!", "Lato2026!"]}') == ["Zima2026!", "Lato2026!"]


@pytest.mark.parametrize(
    "text",
    [
        '{"data_zmiany_hasla": "2026-01-05", "password_change": "2026-01-05"}',
        '{"liczba_haseł": 1200, "first_pass": "done", "compass": "North-West"}',
        '{"password": {"min_length": 8, "policy": "strong-2026"}}',
    ],
)
def test_what_only_mentions_a_password_stays(text):
    assert masked(text) == []


@pytest.mark.parametrize(
    "start", ['"password": {', '"password": [', '"password"', "'password' => "]
)
def test_a_quoted_key_before_a_long_run_is_read_in_linear_time(start):
    for unit in (" ", '"', '"a', "'a' ", start):
        started = time.perf_counter()
        masked(start + unit * (40_000 // len(unit)))
        assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize(
    "text",
    [
        'password = os.environ.get("DB_PASSWORD", "Zima2026!")',
        "password = os.getenv('DB_PASSWORD', 'Zima2026!')",
        "password = os.environ.get('DB_PASSWORD') or 'Zima2026!'",
        'const password = process.env.DB_PASS || "Zima2026!"',
    ],
)
def test_the_password_a_read_of_the_environment_falls_back_on_is_masked(text):
    assert masked(text) == ["Zima2026!"]


@pytest.mark.parametrize("text", ["password: Optional[str] = None", "Hasło: min. 8 znaków"])
def test_an_optional_type_and_a_shortened_length_rule_are_no_password(text):
    assert masked(text) == []
