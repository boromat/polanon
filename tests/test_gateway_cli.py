"""The polanon-gateway command: its safe defaults, and that it never prints a key."""

import pickle
import sys

import pytest

pytest.importorskip("httpx")

from polanon import DEFAULT_ENABLED
from polanon.gateway.__main__ import BAD_SETTING, main

UPSTREAM = ["--upstream", "https://provider.test/v1", "--rules-only"]
KEY = "ab" * 32


class Served:
    """Stands in for uvicorn and keeps what it was asked to serve."""

    def __init__(self):
        self.calls = []

    def __call__(self, app, host, port):
        self.calls.append((app, host, port))

    @property
    def app(self):
        return self.calls[0][0]


def run(argv, environ=None):
    served = Served()
    status = main(argv, environ=environ or {}, serve=served)
    return status, served


def test_the_gateway_listens_on_this_machine_by_default(capsys):
    status, served = run(UPSTREAM)
    assert status == 0
    assert served.calls[0][1:] == ("127.0.0.1", 8787)
    banner = capsys.readouterr().err
    assert "http://127.0.0.1:8787/v1 -> https://provider.test/v1" in banner
    assert "rules alone" in banner
    assert "the client's key is passed on" in banner


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.20", "gateway.lan"])  # noqa: S104
def test_listening_beyond_this_machine_without_a_key_is_refused(host, capsys):
    status, served = run([*UPSTREAM, "--host", host])
    assert status == BAD_SETTING
    assert served.calls == []
    assert "POLANON_GATEWAY_KEY" in capsys.readouterr().err


@pytest.mark.parametrize("host", ["localhost", "::1", "127.0.0.2"])
def test_every_loopback_address_counts_as_this_machine(host):
    status, served = run([*UPSTREAM, "--host", host])
    assert status == 0
    assert served.calls[0][1] == host


def test_with_a_gateway_key_it_may_listen_on_the_network_and_no_key_is_printed(capsys):
    environ = {"POLANON_GATEWAY_KEY": "local-secret", "POLANON_UPSTREAM_KEY": "sk-operator"}
    status, served = run([*UPSTREAM, "--host", "0.0.0.0", "--port", "9000"], environ)  # noqa: S104
    assert status == 0
    assert served.calls[0][1:] == ("0.0.0.0", 9000)  # noqa: S104
    output = capsys.readouterr()
    assert "local-secret" not in output.err + output.out
    assert "sk-operator" not in output.err + output.out
    assert "clients send the gateway key" in output.err
    config = served.app._config
    assert config.gateway_key == "local-secret"
    assert config.upstream_key == "sk-operator"
    assert "local-secret" not in repr(config)


def test_the_operator_s_key_for_the_provider_is_named_in_the_banner(capsys):
    run(UPSTREAM, {"POLANON_UPSTREAM_KEY": "sk-operator"})
    assert "the provider gets the operator's key" in capsys.readouterr().err


def test_a_password_in_the_upstream_is_not_in_the_banner(capsys):
    run(["--upstream", "https://operator:atrapa-hasla@provider.test/v1", "--rules-only"])
    banner = capsys.readouterr().err
    assert "-> https://provider.test/v1;" in banner
    assert "operator:" not in banner
    assert "atrapa-hasla" not in banner


def test_a_key_for_stable_tokens_turns_them_on():
    status, served = run(UPSTREAM, {"POLANON_KEY": KEY})
    assert status == 0
    assert served.app._anonymizer.pseudonyms is not None


@pytest.mark.parametrize("key", ["not hex", "abcd"])
def test_a_key_for_stable_tokens_that_is_not_one_is_refused_without_quoting_it(key, capsys):
    status, served = run(UPSTREAM, {"POLANON_KEY": key})
    assert status == BAD_SETTING
    assert served.calls == []
    err = capsys.readouterr().err
    assert "POLANON_KEY" in err
    assert key not in err


def test_the_options_reach_the_gateway():
    argv = [*UPSTREAM, "--instructions", "none", "--drop-unsupported", "--max-body-mb", "2"]
    argv += ["--timeout", "30", "--no-well-known-names"]
    _, served = run(argv)
    config = served.app._config
    assert config.instructions is None
    assert config.unsupported == "drop"
    assert config.max_body == 2 * 1024 * 1024
    assert config.timeout == 30
    assert served.app._anonymizer.allowlist is None


def test_content_that_cannot_be_masked_may_be_passed_and_the_banner_says_so(capsys):
    _, served = run([*UPSTREAM, "--pass-unsupported"])
    assert served.app._config.unsupported == "pass"
    assert "images and files go to the provider unmasked" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        run([*UPSTREAM, "--pass-unsupported", "--drop-unsupported"])


def test_a94_without_the_model_the_gateway_starts_only_with_the_rules_asked_for(
    monkeypatch, capsys
):
    monkeypatch.setattr("polanon.gateway._build.ner_available", lambda model: False)
    status, served = run(["--upstream", "https://provider.test/v1"])
    assert status == BAD_SETTING
    assert served.calls == []
    said = capsys.readouterr().err
    assert "places and many names go out unmasked" in said
    assert "spacy download pl_core_news_md" in said
    assert "--rules-only" in said
    status, served = run(["--upstream", "https://provider.test/v1", "--rules-only"])
    assert status == 0
    assert "rules alone" in capsys.readouterr().err


def test_without_the_extra_the_command_says_what_to_install(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "polanon.gateway.app", None)
    status, served = run(UPSTREAM)
    assert status == BAD_SETTING
    assert served.calls == []
    assert 'pip install "polanon[gateway]"' in capsys.readouterr().err


def test_paranoid_mode_reaches_the_spacy_guard_and_the_banner(monkeypatch, capsys):
    from polanon.gateway.__main__ import _anonymizer, _parser

    installed = {"spacy", "pl_core_news_md"}
    monkeypatch.setattr(
        "importlib.util.find_spec", lambda name: object() if name in installed else None
    )
    argv = ["--upstream", "https://provider.test/v1", "--paranoid"]
    anonymizer, detection = _anonymizer(_parser().parse_args(argv), {})
    assert anonymizer.guards[-1].mode == "paranoid"
    assert detection == "rules and pl_core_news_md in paranoid mode"
    normal, detection = _anonymizer(_parser().parse_args(argv[:2]), {})
    assert normal.guards[-1].mode == "normal"
    assert "paranoid" not in detection


def test_paranoid_mode_without_the_model_says_it_changes_nothing(capsys):
    status, _ = run([*UPSTREAM, "--paranoid"])
    assert status == 0
    assert "--paranoid needs the spaCy model" in capsys.readouterr().err


def test_the_operator_s_names_stay_readable_even_a_person(tmp_path, capsys):
    """An assistant that speaks for a company has a name and a company of its own in its prompt,
    and masked they made it answer as a token. The operator names them with --allow or a file
    of names, one per line, and they go out as written, a person too; anyone else is masked."""
    from polanon.gateway.__main__ import _anonymizer, _parser

    names = tmp_path / "names.txt"
    names.write_text("# who the assistant speaks for\nKwadrat Sp. z o.o.\n\n", encoding="utf-8")
    argv = [*UPSTREAM, "--allow", "Ola Nowak", "--allow-file", str(names)]
    anonymizer, detection = _anonymizer(_parser().parse_args(argv), {})
    text = "Asystentka Ola Nowak pisze w imieniu firmy Kwadrat Sp. z o.o. do Jana Kowalskiego."
    masked = anonymizer.anonymize_sync(text, {}).anonymized
    assert "Ola Nowak" in masked
    assert "Kwadrat Sp. z o.o." in masked
    assert "Kowalskiego" not in masked
    assert "2 of the operator's names left readable" in detection

    status, _ = run([*UPSTREAM, "--allow-file", str(tmp_path / "missing.txt")])
    assert status == BAD_SETTING
    assert "missing.txt" in capsys.readouterr().err


def test_the_operator_s_names_stay_readable_without_the_well_known_ones():
    from polanon.gateway.__main__ import _anonymizer, _parser

    argv = [*UPSTREAM, "--no-well-known-names", "--allow", "Ola Nowak"]
    anonymizer, _ = _anonymizer(_parser().parse_args(argv), {})
    masked = anonymizer.anonymize_sync("Ola Nowak pisze z Facebooka do Jana Kowalskiego.", {})
    assert masked.anonymized.startswith("Ola Nowak pisze")
    assert "Kowalskiego" not in masked.anonymized


def test_the_mapping_goes_back_to_clients_only_when_the_operator_says_so(capsys):
    status, served = run(UPSTREAM)
    assert status == 0
    assert served.app._config.pii_map is False
    assert "mapping" not in capsys.readouterr().err
    status, served = run([*UPSTREAM, "--pii-map"])
    assert status == 0
    assert served.app._config.pii_map is True
    assert "clients may ask for each call's mapping" in capsys.readouterr().err


def test_browsers_may_call_only_from_the_origins_the_operator_names(capsys):
    status, served = run(UPSTREAM)
    assert status == 0
    assert served.app._config.cors_origins == ()
    assert "browsers" not in capsys.readouterr().err
    argv = [
        *UPSTREAM,
        "--cors-origin",
        "app://obsidian.md",
        "--cors-origin",
        "http://localhost:3000/",
    ]
    status, served = run(argv)
    assert status == 0
    assert served.app._config.cors_origins == ("app://obsidian.md", "http://localhost:3000")
    banner = capsys.readouterr().err
    assert "browsers may call it from app://obsidian.md, http://localhost:3000" in banner


EXTENSION = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
TOKEN = "t0ken-for-the-tests_only"


def test_without_an_upstream_the_gateway_serves_extensions_only_and_says_who_may_call(capsys):
    status, served = run(["--rules-only", "--cors-origin", EXTENSION])
    assert status == 0
    assert served.calls[0][1:] == ("127.0.0.1", 8787)
    config = served.app._config
    assert config.upstream is None
    assert config.cors_origins == (EXTENSION,)
    assert served.app._client is None
    banner = capsys.readouterr().err
    assert "http://127.0.0.1:8787 for extensions, without a provider" in banner
    assert "/polanon/mask and /polanon/restore" in banner
    assert "no token: any program on this machine may call it" in banner
    assert f"browsers may call it from {EXTENSION}" in banner


def test_the_extension_token_comes_from_the_environment_and_is_never_printed(capsys):
    status, served = run(["--rules-only", "--token"], {"POLANON_EXTENSION_TOKEN": TOKEN})
    assert status == 0
    assert served.app._config.extension_token == TOKEN
    assert TOKEN not in repr(served.app._config)
    output = capsys.readouterr()
    assert TOKEN not in output.err + output.out
    assert "the extension sends its token" in output.err


def test_token_without_the_variable_that_holds_it_is_refused(capsys):
    """Asked for the token, the gateway never starts without one, as an empty variable would."""
    for environ in ({}, {"POLANON_EXTENSION_TOKEN": ""}):
        status, served = run(["--rules-only", "--token"], environ)
        assert status == BAD_SETTING
        assert served.calls == []
        assert "POLANON_EXTENSION_TOKEN" in capsys.readouterr().err


def test_the_variable_alone_turns_the_token_on_with_an_upstream_too(capsys):
    status, served = run(UPSTREAM, {"POLANON_EXTENSION_TOKEN": TOKEN})
    assert status == 0
    assert served.app._config.extension_token == TOKEN
    banner = capsys.readouterr().err
    assert "http://127.0.0.1:8787/v1 -> https://provider.test/v1" in banner
    assert "extensions send their token" in banner
    assert TOKEN not in banner


def test_a_token_no_client_could_send_is_refused_without_quoting_it(capsys):
    status, served = run(["--rules-only", "--token"], {"POLANON_EXTENSION_TOKEN": "has a space"})
    assert status == BAD_SETTING
    assert served.calls == []
    err = capsys.readouterr().err
    assert "bearer token" in err
    assert "has a space" not in err


def test_beyond_this_machine_a_gateway_without_an_upstream_needs_the_token_or_the_key(capsys):
    """Nothing can be sent through it, so its token keeps its one API from whoever reaches it;
    with an upstream only the gateway key keeps the provider's endpoints."""
    network = ["--host", "0.0.0.0"]  # noqa: S104
    status, served = run(["--rules-only", *network])
    assert status == BAD_SETTING
    assert served.calls == []
    assert "POLANON_EXTENSION_TOKEN" in capsys.readouterr().err
    status, served = run(["--rules-only", *network], {"POLANON_EXTENSION_TOKEN": TOKEN})
    assert status == 0
    status, served = run(["--rules-only", *network], {"POLANON_GATEWAY_KEY": "local-secret"})
    assert status == 0
    assert "the extension sends the gateway key" in capsys.readouterr().err
    status, served = run([*UPSTREAM, *network], {"POLANON_EXTENSION_TOKEN": TOKEN})
    assert status == BAD_SETTING
    assert served.calls == []
    assert "POLANON_GATEWAY_KEY" in capsys.readouterr().err


@pytest.mark.parametrize("origin", ["*", "null", "obsidian.md"])
def test_an_origin_any_page_could_call_from_or_that_is_not_one_is_refused(origin, capsys):
    status, served = run([*UPSTREAM, "--cors-origin", origin])
    assert status == BAD_SETTING
    assert served.calls == []
    assert "app://obsidian.md" in capsys.readouterr().err


def test_one_call_is_masked_at_a_time_in_the_gateway_s_own_process_by_default(capsys):
    status, served = run(UPSTREAM)
    assert status == 0
    assert served.app._config.workers == 1
    assert served.app._pool is None
    assert "processes" not in capsys.readouterr().err


def test_workers_mask_calls_side_by_side_and_never_carry_the_key(capsys, monkeypatch):
    """Each process builds its anonymizer from the options and reads POLANON_KEY itself, from
    the environment it inherits, so what is pickled to reach it holds the options and no key."""
    monkeypatch.setenv("POLANON_KEY", KEY)
    status, served = run(
        [*UPSTREAM, "--workers", "3", "--allow", "Ola Nowak"], {"POLANON_KEY": KEY}
    )
    assert status == 0
    assert served.app._config.workers == 3
    assert served.app._pool.workers == 3
    assert "masking in 3 processes with rules alone, stable tokens" in capsys.readouterr().err
    build = pickle.dumps(served.app._pool._build)
    assert b"Ola Nowak" in build
    assert KEY.encode() not in build
    assert bytes.fromhex(KEY) not in build


@pytest.mark.parametrize("inherited", [None, "cd" * 32])
def test_workers_that_would_read_another_key_than_the_gateway_s_are_refused(
    inherited, capsys, monkeypatch
):
    """The workers inherit this process's environment, not the one the keys were read from: they
    would mask without the key the banner names, or with another, and their tokens would differ
    from one process to the next."""
    if inherited is None:
        monkeypatch.delenv("POLANON_KEY", raising=False)
    else:
        monkeypatch.setenv("POLANON_KEY", inherited)
    status, served = run([*UPSTREAM, "--workers", "2"], {"POLANON_KEY": KEY})
    assert status == BAD_SETTING
    assert served.calls == []
    refusal = capsys.readouterr().err
    assert "reads POLANON_KEY from this process's environment" in refusal
    assert KEY not in refusal
    assert "cd" * 32 not in refusal
    monkeypatch.delenv("POLANON_KEY", raising=False)
    status, served = run([*UPSTREAM, "--workers", "2"])
    assert status == 0


def test_the_names_of_courts_and_offices_are_readable_by_default_and_the_banner_says_so(capsys):
    status, served = run(UPSTREAM)
    assert status == 0
    assert served.app._anonymizer.institutions == "readable"
    assert served.app._anonymizer.enabled == DEFAULT_ENABLED
    banner = capsys.readouterr().err
    said = "masking with rules alone; names of courts and offices readable, their towns masked;"
    assert said in banner
    assert "left unmasked" not in banner


@pytest.mark.parametrize(
    ("value", "said"),
    [
        ("readable", "names of courts and offices readable, their towns masked"),
        ("readable_with_town", "names of courts and offices readable, their towns too"),
        ("masked", "names of courts and offices masked"),
    ],
)
def test_institutions_reaches_the_anonymizer_and_the_banner(value, said, capsys):
    status, served = run([*UPSTREAM, "--institutions", value])
    assert status == 0
    assert served.app._anonymizer.institutions == value
    assert f"; {said}; the client's key is passed on" in capsys.readouterr().err


def test_an_institutions_value_that_is_none_of_the_three_is_refused(capsys):
    with pytest.raises(SystemExit) as exit_info:
        run([*UPSTREAM, "--institutions", "keep"])
    assert exit_info.value.code == BAD_SETTING
    assert "readable_with_town" in capsys.readouterr().err


def test_skip_takes_types_away_from_the_default_and_the_banner_names_them(capsys):
    """A type is named as a type or as its tokens' label, in any case; DATE, off by default,
    stays off, and every other type stays on."""
    argv = [*UPSTREAM, "--skip", "gps", "--skip", "LAND_REGISTER", "--skip", "KW", "--skip", "DATE"]
    status, served = run(argv)
    assert status == 0
    assert served.app._anonymizer.enabled == DEFAULT_ENABLED - {"COORDINATES", "LAND_REGISTER"}
    banner = capsys.readouterr().err
    assert (
        "names of courts and offices readable, their towns masked; DATE, LAND_REGISTER and "
        "COORDINATES left unmasked; the client's key is passed on"
    ) in banner


def test_without_an_upstream_the_banner_says_what_is_masked_too(capsys):
    argv = ["--rules-only", "--institutions", "readable_with_town", "--skip", "Coordinates"]
    status, served = run(argv)
    assert status == 0
    assert served.app._anonymizer.institutions == "readable_with_town"
    assert "COORDINATES" not in served.app._anonymizer.enabled
    assert (
        "masking with rules alone; names of courts and offices readable, their towns too; "
        "COORDINATES left unmasked; no token"
    ) in capsys.readouterr().err


@pytest.mark.parametrize("name", ["GSP", "PERSONS", "<GPS_1>"])
def test_a_type_to_skip_that_is_none_is_refused_with_every_name_that_is(name, capsys):
    """Refused before the gateway starts: a gateway that masks other types than it was told to is
    one its operator does not see."""
    with pytest.raises(SystemExit) as exit_info:
        run([*UPSTREAM, "--skip", name])
    assert exit_info.value.code == BAD_SETTING
    refusal = capsys.readouterr().err
    assert f"{name!r} is no entity type" in refusal
    assert "COORDINATES (GPS)" in refusal
    assert "LAND_REGISTER (KW)" in refusal


def test_workers_build_their_anonymizers_with_the_same_choice_of_what_to_mask(capsys, monkeypatch):
    """What is pickled to reach a worker holds the options, and the worker builds from them."""
    monkeypatch.delenv("POLANON_KEY", raising=False)
    argv = [*UPSTREAM, "--workers", "2", "--institutions", "masked", "--skip", "GPS"]
    status, served = run(argv)
    assert status == 0
    built = pickle.loads(pickle.dumps(served.app._pool._build))()  # noqa: S301 - built here
    assert built.institutions == "masked"
    assert built.enabled == DEFAULT_ENABLED - {"COORDINATES"}
    assert (
        "masking in 2 processes with rules alone; names of courts and offices masked; "
        "COORDINATES left unmasked"
    ) in capsys.readouterr().err


@pytest.mark.parametrize("count", ["0", "-1"])
def test_fewer_than_one_worker_is_refused(count, capsys):
    status, served = run([*UPSTREAM, "--workers", count])
    assert status == BAD_SETTING
    assert served.calls == []
    assert "workers is 1 or more" in capsys.readouterr().err


ARBITER_PACKAGES = {"spacy", "pl_core_news_md", "onnxruntime", "tokenizers"}


def test_the_arbiter_asked_for_is_never_left_out_quietly(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        "importlib.util.find_spec", lambda name: object() if name in ARBITER_PACKAGES else None
    )
    base = ["--upstream", "https://provider.test/v1", "--arbiter", "--fastpdn-dir", str(tmp_path)]
    status, served = run([*base, "--paranoid"])
    assert status == BAD_SETTING
    assert "leave out --paranoid" in capsys.readouterr().err
    status, served = run([*base, "--rules-only"])
    assert status == BAD_SETTING
    assert "leave out --rules-only" in capsys.readouterr().err
    status, served = run(base)
    assert status == BAD_SETTING
    assert served.calls == []
    assert "python -m polanon.fastpdn" in capsys.readouterr().err


def test_the_arbiter_reaches_the_guards_and_the_banner(tmp_path, monkeypatch, capsys):
    from polanon.guards.arbiter import ArbiterGuard

    monkeypatch.setattr(
        "importlib.util.find_spec", lambda name: object() if name in ARBITER_PACKAGES else None
    )
    for name in ("model.onnx", "tokenizer.json", "config.json"):
        (tmp_path / name).write_bytes(b"")
    status, served = run(
        ["--upstream", "https://provider.test/v1", "--arbiter", "--fastpdn-dir", str(tmp_path)]
    )
    assert status == 0
    assert isinstance(served.app._anonymizer.guards[-1], ArbiterGuard)
    assert "pl_core_news_md and FastPDN, the arbiter deciding" in capsys.readouterr().err


def test_the_headers_to_pass_on_reach_the_gateway(capsys):
    _, served = run([*UPSTREAM, "--pass-header", "Helicone-Auth", "--pass-header", "X-Trace"])
    assert served.app._config.pass_headers == ("helicone-auth", "x-trace")
    status, _ = run([*UPSTREAM, "--pass-header", "Cookie"])
    assert status == BAD_SETTING
    assert "'Cookie' cannot be passed on" in capsys.readouterr().err


@pytest.mark.parametrize("port", ["99999", "-1", "x", "80.5"])
def test_a_port_that_is_none_is_refused_before_anything_starts(port, capsys):
    """99999 ended in a traceback of asyncio, after the banner had said the gateway was on."""
    with pytest.raises(SystemExit) as exit_info:
        run([f"--port={port}"])
    assert exit_info.value.code == BAD_SETTING
    captured = capsys.readouterr()
    assert "is no port: give a number from 1 to 65535" in captured.err
    assert "polanon gateway on" not in captured.err
