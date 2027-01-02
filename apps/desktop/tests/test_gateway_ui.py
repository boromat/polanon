"""The screen that connects other tools, in a real browser. All data is invented.

pytest apps/desktop/tests/test_gateway_ui.py --browser firefox --browser webkit
"""

import json
import re

import pytest

pytest.importorskip("playwright")

from fake_ai import KEY
from playwright.sync_api import Page, expect
from test_chat_ui import _nothing_leaves, connect, open_page, start  # noqa: F401 - fixtures
from test_gateway import TEXT, _own_port, ask, call, refuses, text_of  # noqa: F401 - a fixture


def open_screen(page: Page, server, provider="anthropic") -> None:
    open_page(page, server)
    if provider:
        connect(page, provider)
    page.click("#open-gateway")
    expect(page.locator("#tools h1")).to_be_visible()


def turn_on(page: Page) -> None:
    page.click("#gateway-on")
    expect(page.locator("#gateway-state")).to_have_attribute("data-state", "ready", timeout=30_000)


def held(server):
    return server.chat.gateway.view()


def test_without_an_ai_it_leads_to_connecting_one(page: Page, start) -> None:  # noqa: F811
    open_screen(page, start(), provider=None)
    expect(page.locator("#gateway-on")).to_have_count(0)
    page.click("#gateway-connect")
    expect(page.locator("#settings h1")).to_have_text("Połącz swoje AI")


def test_the_switch_starts_and_stops_it(page: Page, start) -> None:  # noqa: F811
    server = start()
    open_screen(page, server)
    expect(page.locator("#gateway-on")).not_to_be_checked()
    expect(page.locator("#gateway-state")).to_have_text("Wyłączona")
    expect(page.locator(".snippet")).to_have_count(0)
    turn_on(page)
    view = held(server)
    expect(page.locator("#gateway-state")).to_have_text(f"Działa na porcie {view['port']}")
    assert ask(view, "anthropic")[0] == 200
    expect(page.locator("#gateway-count")).to_contain_text("odpowiedzią: 1")
    page.click("#open-settings")
    page.click("#open-gateway")
    expect(page.locator("#gateway-on")).to_be_checked()
    page.click("#gateway-on")
    expect(page.locator("#gateway-state")).to_have_text("Wyłączona")
    expect(page.locator(".snippet")).to_have_count(0)
    assert refuses(view["port"])


def test_the_commands_for_claude_code_are_ready_to_paste(
    page: Page,
    start,  # noqa: F811
    fake,
) -> None:
    server = start()
    open_screen(page, server)
    turn_on(page)
    view = held(server)
    address, key = f"http://127.0.0.1:{view['port']}", view["key"]
    assert page.inner_text("#claude-powershell code").splitlines() == [
        f'$env:ANTHROPIC_BASE_URL = "{address}"',
        f'$env:ANTHROPIC_AUTH_TOKEN = "{key}"',
        "claude",
    ]
    assert page.inner_text("#claude-shell code").splitlines() == [
        f'export ANTHROPIC_BASE_URL="{address}"',
        f'export ANTHROPIC_AUTH_TOKEN="{key}"',
        "claude",
    ]
    settings = json.loads(page.inner_text("#claude-settings code"))
    assert settings == {"env": {"ANTHROPIC_BASE_URL": address, "ANTHROPIC_AUTH_TOKEN": key}}
    expect(page.locator("#gateway-others .callout")).to_contain_text("inne niż Anthropic")
    # What is written there works: the address, and the key as the bearer token it becomes.
    given = settings["env"]
    status, answer = call(
        int(given["ANTHROPIC_BASE_URL"].rsplit(":", 1)[1]),
        "/v1/messages?beta=true",
        {
            "model": "model-a",
            "max_tokens": 9,
            "stream": True,
            "messages": [{"role": "user", "content": TEXT}],
        },
        {"Authorization": f"Bearer {given['ANTHROPIC_AUTH_TOKEN']}"},
    )
    assert status == 200
    assert text_of(answer, "anthropic", True).endswith(TEXT)
    assert "Kowalski" not in fake.everything()


def test_the_settings_for_other_tools(page: Page, start) -> None:  # noqa: F811
    server = start()
    open_screen(page, server, "openai")
    turn_on(page)
    view = held(server)
    address = f"http://127.0.0.1:{view['port']}/v1"
    for block in ("any", "n8n", "webui"):
        shown = page.locator(f"#gateway-{block} dd").all_inner_texts()
        assert shown == [address, view["key"]]
    yaml = page.inner_text("#gateway-libre code")
    for line in (f'apiKey: "{view["key"]}"', f'baseURL: "{address}"', 'default: ["model-a"]'):
        assert line in yaml
    expect(page.locator("#gateway-docker code")).to_have_text(
        f"http://host.docker.internal:{view['port']}/v1"
    )
    expect(page.locator("#gateway-claude .callout").first).to_contain_text("z Anthropic")
    expect(page.locator("#claude-powershell")).to_have_count(0)


def test_every_block_has_its_copy_button(page: Page, start, browser_name) -> None:  # noqa: F811
    server = start()
    if browser_name == "chromium":
        page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    else:
        page.add_init_script(
            "Object.defineProperty(navigator, 'clipboard', {value: {"
            "writeText: async text => { window.copied = text; },"
            "readText: async () => window.copied}})"
        )
    open_page(page, server)
    connect(page, "openai")
    page.click("#open-settings")
    connect(page, "anthropic")
    page.click("#open-gateway")
    turn_on(page)
    # Anthropic, connected last, is chosen already. Each choice here draws blocks not there before,
    # so waiting for them waits for the gateway to have started again.
    for provider, panel, count in (("openai", "others", 8), ("anthropic", "claude", 5)):
        page.select_option("#gateway-to", provider)
        expect(page.locator(f"#gateway-{panel} .snippet").first).to_be_visible(timeout=30_000)
        blocks, buttons = page.locator(".snippet code"), page.locator(".snippet .copy")
        expect(blocks).to_have_count(count)
        expect(buttons).to_have_count(count)
        for index in range(count):
            buttons.nth(index).click()
            expect(buttons.nth(index)).to_contain_text("Skopiowano")
            copied = page.evaluate("() => navigator.clipboard.readText()")
            assert copied.replace("\r\n", "\n") == blocks.nth(index).text_content()


def test_the_key_of_the_ai_is_not_on_the_page(page: Page, start) -> None:  # noqa: F811
    server = start()
    open_screen(page, server)
    turn_on(page)
    kept = page.evaluate(
        "() => document.documentElement.outerHTML + JSON.stringify({...sessionStorage})"
        " + JSON.stringify({...localStorage}) + document.cookie + location.href"
    )
    assert KEY not in kept
    stored = page.evaluate(
        "() => JSON.stringify({...sessionStorage}) + JSON.stringify({...localStorage})"
        " + location.href"
    )
    assert held(server)["key"] not in stored


def test_a_new_key_after_a_question(page: Page, start) -> None:  # noqa: F811
    server = start()
    open_screen(page, server)
    turn_on(page)
    before = held(server)["key"]
    page.click("#gateway-key")
    page.click("dialog [data-no]")
    assert held(server)["key"] == before
    page.click("#gateway-key")
    page.click("dialog [data-yes]")
    expect(page.locator("#gateway-any dd").last).not_to_have_text(before, timeout=30_000)
    expect(page.locator("#gateway-any dd").last).to_have_text(held(server)["key"])


@pytest.mark.console_errors
def test_why_it_did_not_start(page: Page, start, monkeypatch) -> None:  # noqa: F811
    server = start()
    open_screen(page, server)
    monkeypatch.setattr("polanon_desktop.gateway._START_SECONDS", 0)
    page.click("#gateway-on")
    expect(page.locator("#tools [role=alert]")).to_contain_text("nie uruchomiła")
    expect(page.locator("#gateway-on")).not_to_be_checked()


@pytest.mark.console_errors
def test_the_page_itself_cannot_call_it(page: Page, start, fake) -> None:  # noqa: F811
    """The rule of the page stays as it was: it connects to its own server and to nothing else."""
    server = start()
    open_screen(page, server)
    turn_on(page)
    before = len(fake.requests)
    blocked = page.evaluate(
        """async port => {
            const seen = [];
            document.addEventListener(
                'securitypolicyviolation', e => seen.push(e.effectiveDirective));
            const failed = await fetch(`http://127.0.0.1:${port}/health`)
                .then(() => false, () => true);
            await new Promise(resolve => setTimeout(resolve, 200));
            return {seen, failed};
        }""",
        held(server)["port"],
    )
    assert blocked == {"seen": ["connect-src"], "failed": True}
    assert len(fake.requests) == before


@pytest.mark.parametrize("language", ["pl", "en"])
def test_it_says_what_it_does_not_do(page: Page, start, language) -> None:  # noqa: F811
    open_screen(page, start(language=language))
    turn_on(page)
    said = page.inner_text("#tools")
    assert len(re.findall("pseudonimizacja, a nie|pseudonymisation, not", said)) == 1
    expect(page.locator(".points li")).to_have_count(4)
    plan = page.locator("#gateway-subscription")
    expect(plan).to_contain_text("Claude Pro")
    expect(plan).to_contain_text("nie podłączysz" if language == "pl" else "cannot connect")
    assert "{" not in re.sub(r"\{\s*\"env\".*?\}\s*\}", "", said, flags=re.S)


@pytest.mark.parametrize("width", [375, 1100])
@pytest.mark.parametrize("provider", ["openai", "anthropic"])
def test_it_fits_the_window(page: Page, start, width, provider) -> None:  # noqa: F811
    open_screen(page, start(), provider)
    turn_on(page)
    page.set_viewport_size({"width": width, "height": 800})
    wide = page.evaluate(
        "() => Math.max(...['stage', 'tools'].map(id => document.getElementById(id))"
        ".map(box => box.scrollWidth - box.clientWidth))"
    )
    assert wide <= 0
