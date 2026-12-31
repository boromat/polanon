"""Start the masking gateway on this machine: ``polanon-gateway --upstream URL``.

    polanon-gateway --upstream https://api.openai.com/v1
    polanon-gateway --upstream http://localhost:11434/v1 --port 8788       # a local Ollama
    polanon-gateway --upstream https://openrouter.ai/api/v1 --cors-origin app://obsidian.md
    polanon-gateway --cors-origin chrome-extension://<id> --token          # for an extension

The tool that talks to the model then points its base URL at ``http://127.0.0.1:8787/v1``. A
browser extension calls ``/polanon/mask`` and ``/polanon/restore``, the extension API, which the
gateway serves with an upstream or without one; without one it sends nothing anywhere. The
gateway listens on this machine only unless told otherwise, and then only with a key every client
must send. A browser, or an app built on one such as Obsidian, may call it only from the origins
``--cors-origin`` names. ``--workers N`` masks N calls at once, in processes of their own.
``--institutions`` says what the names of courts and public offices become, readable by default,
and ``--skip TYPE`` leaves a type of value unmasked. Keys come from the environment, never from
the command line, where other users of the machine could read them:

    POLANON_UPSTREAM_KEY      the provider's key, sent in place of the client's own
    POLANON_GATEWAY_KEY       the key clients must send; required to listen beyond this machine
    POLANON_EXTENSION_TOKEN   the token the extension API takes; --token refuses to start without
    POLANON_KEY               64 hexadecimal characters: stable tokens, the same in every call
"""

from __future__ import annotations

import argparse
import functools
import ipaddress
import logging
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal

from polanon._options import parsed
from polanon.gateway._build import anonymizer as _anonymizer
from polanon.gateway._build import worker_anonymizer
from polanon.institutions import INSTITUTION_MODES
from polanon.policy import ENTITY_TYPES, entity_type_named

#: Exit status for a setting the gateway refuses to start with.
BAD_SETTING = 2

_INSTALL_HINT = 'the gateway needs its extra: pip install "polanon[gateway]"'

Serve = Callable[[Any, str, int], None]


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    serve: Serve | None = None,
) -> int:
    """Parse the settings, build the gateway and serve it until it is stopped.

    Args:
        argv: the arguments; None reads them from the command line.
        environ: where the keys are read from; None reads the process's environment. With
            ``--workers`` its POLANON_KEY must be the process's own, which the workers inherit.
        serve: runs the application; None serves it with uvicorn.

    Returns:
        The exit status: 0 after a clean stop, 2 for a setting the gateway refuses.
    """
    args = parsed(_parser(), argv)
    env = os.environ if environ is None else environ
    try:
        from polanon.gateway.app import Gateway, GatewayConfig
    except ImportError:
        print(_INSTALL_HINT, file=sys.stderr)
        return BAD_SETTING
    gateway_key = env.get("POLANON_GATEWAY_KEY") or None
    extension_token = env.get("POLANON_EXTENSION_TOKEN") or None
    if args.token and extension_token is None:
        print(
            "--token takes the token from POLANON_EXTENSION_TOKEN, which is not set: set it, "
            'such as to the output of python -c "import secrets; print(secrets.token_urlsafe(32))"'
            ", and give the extension the same token",
            file=sys.stderr,
        )
        return BAD_SETTING
    # Without an upstream nothing can be sent through the gateway: the extension token alone then
    # keeps its one API from whoever reaches it.
    locked = gateway_key is not None or (args.upstream is None and extension_token is not None)
    if not _loopback(args.host) and not locked:
        what = "send through it" if args.upstream else "mask and restore with it"
        keys = "POLANON_GATEWAY_KEY" if args.upstream else "POLANON_EXTENSION_TOKEN"
        print(
            f"refusing to listen on {args.host} without a key: anyone who reaches it could {what}. "
            f"Set {keys}, or keep the default --host 127.0.0.1.",
            file=sys.stderr,
        )
        return BAD_SETTING
    if args.workers > 1 and _key(env) != _key(os.environ):
        # Each worker reads the key from the environment it inherits, which is this process's:
        # with another key, or none, its tokens would not be the ones the banner promises.
        print(
            "with --workers each masking process reads POLANON_KEY from this process's "
            "environment, which does not hold the key given: set it there",
            file=sys.stderr,
        )
        return BAD_SETTING
    try:
        anonymizer, detection = _anonymizer(args, env)
        config = GatewayConfig(
            upstream=args.upstream,
            upstream_key=env.get("POLANON_UPSTREAM_KEY") or None,
            gateway_key=gateway_key,
            instructions=None if args.instructions == "none" else args.instructions,
            unsupported=_unsupported(args),
            max_body=args.max_body_mb * 1024 * 1024,
            timeout=args.timeout,
            max_calls=args.max_calls,
            request_timeout=args.request_timeout,
            pii_map=args.pii_map,
            workers=args.workers,
            cors_origins=tuple(args.cors_origin),
            extension_token=extension_token,
            pass_headers=tuple(args.pass_header),
        )
        app = Gateway(anonymizer, config, build=functools.partial(worker_anonymizer, args))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return BAD_SETTING
    print(_banner(args, config, detection), file=sys.stderr)
    (serve or _uvicorn)(app, args.host, args.port)
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="polanon-gateway",
        description=(
            "Mask calls to an OpenAI-compatible API or to Anthropic's Messages API on this "
            "machine, restore the answers; mask and restore for a browser extension."
        ),
    )
    parser.add_argument(
        "--upstream",
        default=None,
        metavar="URL",
        help="the provider's API root, such as https://api.openai.com/v1; without it the gateway "
        "serves only the extension API, /polanon/mask and /polanon/restore, and sends nothing "
        "anywhere",
    )
    parser.add_argument(
        "--host", default="127.0.0.1", help="address to listen on (default: 127.0.0.1)"
    )
    parser.add_argument(
        "--port", type=_port, default=8787, help="port to listen on (default: 8787)"
    )
    parser.add_argument(
        "--rules-only",
        action="store_true",
        help="mask with the rules alone, without the spaCy model, even when it is installed",
    )
    parser.add_argument(
        "--spacy-model",
        default="pl_core_news_md",
        metavar="NAME",
        help="the spaCy model to load (default: %(default)s)",
    )
    parser.add_argument(
        "--paranoid",
        action="store_true",
        help="mask every name the spaCy model finds, also in English prose, code and "
        "identifiers: less gets through, and many more words become tokens the model cannot read",
    )
    parser.add_argument(
        "--arbiter",
        action="store_true",
        help="read the Polish lines with FastPDN too and let the arbiter decide: more people and "
        "places masked, fewer words that name nobody; needs polanon[arbiter] and FastPDN exported "
        "once with python -m polanon.fastpdn",
    )
    parser.add_argument(
        "--fastpdn-dir",
        default=None,
        metavar="DIR",
        help="where FastPDN was exported, for --arbiter (default: ~/.cache/polanon/fastpdn)",
    )
    parser.add_argument(
        "--forget-texts",
        action="store_true",
        help="read every text anew instead of remembering what was found in it, so how "
        "long an answer takes tells nobody whether the text was sent before: for clients who share "
        "one key and one address, such as the users of one chat server. A long chat is masked "
        "more slowly",
    )
    parser.add_argument(
        "--no-well-known-names",
        action="store_true",
        help="also mask names on the well-known list, such as Facebook, Excel or ZUS",
    )
    parser.add_argument(
        "--allow",
        action="append",
        default=[],
        metavar="NAME",
        help="a name to leave readable, such as the assistant's own or its company's, a person's "
        "too; may be given many times",
    )
    parser.add_argument(
        "--allow-file",
        metavar="PATH",
        help="a file of names to leave readable, one per line; a line starting with # is skipped",
    )
    parser.add_argument(
        "--institutions",
        choices=INSTITUTION_MODES,
        default="readable",
        help="what the names of courts, prosecutors' offices and public authorities become: "
        "readable but for their town, which stays masked as a place (the default), readable "
        "with their town too, or masked as any organisation",
    )
    parser.add_argument(
        "--skip",
        action="append",
        default=[],
        type=_entity_type,
        metavar="TYPE",
        help="a type of value to leave unmasked, named as a type or as its tokens' label in any "
        "case, such as COORDINATES or GPS; may be given many times, and every other type is "
        "masked",
    )
    parser.add_argument(
        "--instructions",
        choices=("pl", "en", "none"),
        default="pl",
        help="language of the note telling the model what the tokens are, or none (default: pl)",
    )
    parser.add_argument(
        "--cors-origin",
        action="append",
        default=[],
        metavar="ORIGIN",
        help="an origin a browser may call the gateway from, such as app://obsidian.md for "
        "Obsidian's plugins or chrome-extension://<id> for an extension: its preflight is "
        "answered and the answers name it; may be given many times, never as *. A call from any "
        "other web page is refused",
    )
    parser.add_argument(
        "--pass-header",
        action="append",
        default=[],
        metavar="NAME",
        help="a header of the tool's calls to pass on to the provider, unmasked, besides those the "
        "providers' APIs read, such as Helicone-Auth; may be given many times. Every other header "
        "stays at the gateway",
    )
    parser.add_argument(
        "--token",
        action="store_true",
        help="the extension API takes the token in POLANON_EXTENSION_TOKEN, which the extension "
        "sends as a bearer token, and nothing else opens it: other programs on this machine send "
        "no origin, so CORS does not keep them out. Without the variable the gateway does not "
        "start; the variable alone turns the token on too",
    )
    parser.add_argument(
        "--pii-map",
        action="store_true",
        help='let a client that sends "return_pii_map": true have the mapping of its call, token '
        "to original, with the answer; the provider never sees it",
    )
    unsupported = parser.add_mutually_exclusive_group()
    unsupported.add_argument(
        "--drop-unsupported",
        action="store_true",
        help="leave out content that cannot be masked, such as images, rather than refuse the call",
    )
    unsupported.add_argument(
        "--pass-unsupported",
        action="store_true",
        help="send content that cannot be masked, such as images and files, to the provider as it "
        "is, unmasked, rather than refuse the call; text beside them is masked",
    )
    parser.add_argument(
        "--max-body-mb",
        type=_count,
        default=10,
        metavar="MB",
        help="largest request, in MB (default: 10); all the requests at once may take ten times "
        "as much",
    )
    parser.add_argument(
        "--max-calls",
        type=_count,
        default=100,
        metavar="N",
        help="how many calls are served at once, those waiting to be masked and those streaming "
        "included; one more is refused with a 503, which clients send again (default: 100)",
    )
    parser.add_argument(
        "--request-timeout",
        type=_seconds,
        default=60.0,
        metavar="SECONDS",
        help="seconds a client has to send its request (default: 60)",
    )
    parser.add_argument(
        "--timeout",
        type=_seconds,
        default=600.0,
        metavar="SECONDS",
        help="seconds to wait for the provider (default: 600)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        metavar="N",
        help="mask N calls at once, each in a process of its own with its own copy of the spaCy "
        "model, about 330 MB each; one at a time in this process by default",
    )
    return parser


def _loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _key(env: Mapping[str, str]) -> str | None:
    return env.get("POLANON_KEY") or None


def _unsupported(args: argparse.Namespace) -> Literal["refuse", "drop", "pass"]:
    if args.drop_unsupported:
        return "drop"
    return "pass" if args.pass_unsupported else "refuse"


def _port(value: str) -> int:
    """The port --port names, or what one is, as argparse reports it; 0 takes any free one."""
    if value.isdecimal() and int(value) <= 65535:
        return int(value)
    raise argparse.ArgumentTypeError(f"{value!r} is no port: give a number from 1 to 65535")


def _count(value: str) -> int:
    """The whole number a limit is given as, or what one is, as argparse reports it."""
    if value.isdecimal() and int(value) >= 1:
        return int(value)
    raise argparse.ArgumentTypeError(f"{value!r} is no limit: give a whole number, 1 or more")


def _seconds(value: str) -> float:
    """The seconds a time limit is given as, or what one is, as argparse reports it."""
    try:
        seconds = float(value)
    except ValueError:
        seconds = 0.0
    if seconds > 0:  # false for NaN too
        return seconds
    raise argparse.ArgumentTypeError(f"{value!r} is no time: give seconds, more than zero")


def _entity_type(name: str) -> str:
    """The entity type --skip names, or the reason it names none, as argparse reports it."""
    try:
        return entity_type_named(name)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


#: What the banner says the names of courts, prosecutors' offices and public authorities become.
_INSTITUTIONS = {
    "readable": "names of courts and offices readable, their towns masked",
    "readable_with_town": "names of courts and offices readable, their towns too",
    "masked": "names of courts and offices masked",
}


def _what_is_masked(args: argparse.Namespace) -> str:
    """What the banner says of the names of institutions, and of the types --skip leaves out."""
    said = _INSTITUTIONS[args.institutions]
    skipped = [entity for entity in ENTITY_TYPES if entity in args.skip]
    if skipped:
        listed = skipped[0] if len(skipped) == 1 else f"{', '.join(skipped[:-1])} and {skipped[-1]}"
        said += f"; {listed} left unmasked"
    return said


def _banner(args: argparse.Namespace, config: Any, detection: str) -> str:
    """One line on what the gateway does, with no key in it."""
    workers = f" in {config.workers} processes" if config.workers > 1 else ""
    masking = f"masking{workers} with {detection}; {_what_is_masked(args)}"
    origins = ", ".join(config.cors_origins)
    cors = f"; browsers may call it from {origins}" if origins else ""
    if config.upstream is None:
        if config.extension_token:
            access = "the extension sends its token"
        elif config.gateway_key:
            access = "the extension sends the gateway key"
        else:
            access = "no token: any program on this machine may call it"
        return (
            f"polanon gateway on http://{args.host}:{args.port} for extensions, without a "
            f"provider: /polanon/mask and /polanon/restore; {masking}; {access}{cors}"
        )
    if config.gateway_key:
        keys = "clients send the gateway key"
    elif config.upstream_key:
        keys = "the provider gets the operator's key"
    else:
        keys = "the client's key is passed on"
    from polanon.gateway.app import provider_address

    provider = provider_address(args.upstream)[0]
    unmasked = "; images and files go to the provider unmasked" if args.pass_unsupported else ""
    mapping = "; clients may ask for each call's mapping" if config.pii_map else ""
    extension = "; extensions send their token" if config.extension_token else ""
    return (
        f"polanon gateway on http://{args.host}:{args.port}/v1 -> {provider}; "
        f"{masking}; {keys}{unmasked}{mapping}{extension}{cors}"
    )


def _uvicorn(app: Any, host: str, port: int) -> None:  # pragma: no cover - starts a real server
    try:
        import uvicorn

        from polanon.gateway._server import server_config
    except ImportError:
        print(_INSTALL_HINT, file=sys.stderr)
        raise SystemExit(BAD_SETTING) from None
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    uvicorn.Server(server_config(app, host, port)).run()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
