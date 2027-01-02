"""What is kept on the disk, and that nobody can read it there. All data is invented."""

import json
import secrets
import sys

import pytest
from fake_ai import MemoryStore

from polanon_desktop import storage
from polanon_desktop.storage import History, Settings
from polanon_desktop.vault import Vault, VaultError, system_store

HEAD = {"title": "Rozmowa o Gerwazym Ćwiklińskim", "created": 1.0, "updated": 2.0}
BODY = {"messages": ["Gerwazy Ćwikliński, PESEL 50810112354"], "half": "\ud83d"}


@pytest.fixture
def store():
    return MemoryStore()


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "data"


def opened(folder, store):
    return History(folder, Vault("test", store))


def on_disk(folder):
    files = [path for path in folder.rglob("*") if path.is_file() and path.suffix != ".lock"]
    return b"".join(path.read_bytes() for path in files)


def test_a_conversation_comes_back_and_the_file_says_nothing_of_it(folder, store):
    history = opened(folder, store)
    assert history.save("a", HEAD, BODY)
    assert history.save("a", {**HEAD, "updated": 3.0}, BODY)
    history.close()
    data = on_disk(folder)
    for word in ("Gerwaz", "wikli", "50810112354", "Rozmowa", "title", "messages"):
        assert word.encode() not in data
    again = opened(folder, store)
    assert again.heads() == {"a": {**HEAD, "updated": 3.0}}
    assert again.body("a") == BODY
    again.close()


def test_nothing_is_made_before_there_is_something_to_keep(folder, store):
    history = opened(folder, store)
    assert history.state == storage.READY
    assert history.heads() == {}
    history.close()
    assert not folder.exists()
    assert store.secrets == {}


def test_a_deleted_conversation_is_out_of_the_file(folder, store):
    history = opened(folder, store)
    for name in ("a", "b"):
        history.save(name, HEAD, {"text": "x" * 50_000})
    sealed = history._database.execute("SELECT body FROM chats WHERE id = 'a'").fetchone()[0]
    size = (folder / "history.sqlite3").stat().st_size
    # A long piece lies in several pages of the file.
    parts = [sealed[i : i + 64] for i in range(0, len(sealed) - 64, 500)]
    assert sum(part in on_disk(folder) for part in parts) > 80
    assert history.delete("a")
    assert history.body("a") is None
    assert history.body("b")
    history.close()
    assert sum(part in on_disk(folder) for part in parts) == 0
    assert (folder / "history.sqlite3").stat().st_size < size


@pytest.mark.parametrize("lost", ["missing", "other", "nonsense"])
def test_without_the_key_the_file_is_left_as_it_is(folder, store, lost):
    history = opened(folder, store)
    history.save("a", HEAD, BODY)
    history.close()
    (place,) = store.secrets
    right = store.secrets[place]
    if lost == "missing":
        del store.secrets[place]
    else:
        store.secrets[place] = "A" * 43 + "=" if lost == "other" else "*"
    before = (folder / "history.sqlite3").read_bytes()
    locked = opened(folder, store)
    assert locked.state == storage.LOCKED
    assert locked.heads() == {}
    assert not locked.save("b", HEAD, BODY)
    assert not locked.delete("a")
    locked.close()
    assert (folder / "history.sqlite3").read_bytes() == before
    store.secrets[place] = right
    found = opened(folder, store)
    assert found.body("a") == BODY
    found.close()


def test_a_store_that_does_not_answer_loses_nothing(folder, store):
    history = opened(folder, store)
    history.save("a", HEAD, BODY)
    history.close()
    store.broken = True
    assert opened(folder, store).state == storage.LOCKED
    store.broken = False
    found = opened(folder, store)
    assert found.body("a") == BODY
    found.close()


def test_a_store_that_takes_no_key_keeps_no_history(folder, store):
    store.broken = True
    history = opened(folder, store)
    assert not history.save("a", HEAD, BODY)
    assert history.state == storage.NO_STORE
    assert b"wikli" not in on_disk(folder)


def test_without_a_credential_store_there_is_no_history(folder):
    history = History(folder, Vault("test"))
    assert history.state == storage.NO_STORE
    assert not history.save("a", HEAD, BODY)
    assert not folder.exists()


@pytest.mark.parametrize(
    "damage", [b"this is no database " * 300, b"SQLite format 3\0" + b"x" * 999]
)
def test_a_damaged_file_is_said_to_be_and_left(folder, store, damage):
    folder.mkdir()
    (folder / "history.sqlite3").write_bytes(damage)
    history = opened(folder, store)
    assert history.state == storage.DAMAGED
    assert not history.save("a", HEAD, BODY)
    assert (folder / "history.sqlite3").read_bytes() == damage
    assert history.clear()
    assert history.save("a", HEAD, BODY)
    history.close()


def test_a_piece_that_was_changed_or_moved_does_not_open(folder, store):
    history = opened(folder, store)
    history.save("a", HEAD, {"who": "a"})
    history.save("b", HEAD, {"who": "b"})
    history.save("c", HEAD, {"who": "c"})
    database = history._database
    database.execute("UPDATE chats SET body = (SELECT body FROM chats WHERE id='b') WHERE id='a'")
    sealed = bytearray(database.execute("SELECT body FROM chats WHERE id='c'").fetchone()[0])
    sealed[-1] ^= 1
    database.execute("UPDATE chats SET body = ? WHERE id='c'", (bytes(sealed),))
    assert history.body("a") is None
    assert history.body("b") == {"who": "b"}
    assert history.body("c") is None
    assert len(history.heads()) == 3
    history.close()


def test_a_second_program_does_not_write_the_same_file(folder, store):
    first = opened(folder, store)
    first.save("a", HEAD, BODY)
    second = opened(folder, store)
    assert second.state == storage.BUSY
    assert not second.save("b", HEAD, BODY)
    assert not second.clear()
    first.close()
    third = opened(folder, store)
    assert list(third.heads()) == ["a"]
    third.close()


def test_deleting_everything_takes_the_key_too(folder, store):
    history = opened(folder, store)
    history.save("a", HEAD, BODY)
    assert history.clear()
    assert store.secrets == {}
    assert not (folder / "history.sqlite3").exists()
    assert history.state == storage.READY
    history.close()


def test_a_closed_history_does_not_open_again(folder, store):
    history = opened(folder, store)
    history.close()
    assert not history.save("a", HEAD, BODY)
    assert not folder.exists()


def test_the_settings_stay_and_broken_ones_are_none(folder):
    settings = Settings(folder)
    assert settings.get("review", True) is True
    settings.set("review", False)
    assert Settings(folder).get("review", True) is False
    assert Settings(folder).get("review", "text") == "text"
    for text in ("", "{", "[]", "null", "[" * 100_000):
        (folder / "settings.json").write_text(text, encoding="utf-8")
        assert Settings(folder).get("review", True) is True


def test_the_folder_goes_unless_something_else_is_in_it(folder):
    Settings(folder).set("a", 1)
    assert storage.remove_folder(folder)
    assert not folder.exists()
    Settings(folder).set("a", 1)
    (folder / "someone-elses.txt").write_text("x", encoding="utf-8")
    assert storage.remove_folder(folder)
    assert [path.name for path in folder.iterdir()] == ["someone-elses.txt"]


@pytest.mark.skipif(sys.platform == "win32", reason="a profile on Windows is its owner's already")
def test_the_folder_is_for_one_user(folder):
    Settings(folder).set("a", 1)
    assert folder.stat().st_mode & 0o077 == 0


# ---------- The vault ----------


def test_an_error_of_the_store_does_not_hold_the_secret():
    store = MemoryStore()
    store.broken = True
    vault = Vault("test", store)
    for call in (
        lambda: vault.get("a"),
        lambda: vault.set("a", "s3cret"),
        lambda: vault.delete("a"),
    ):
        with pytest.raises(VaultError) as caught:
            call()
        assert str(caught.value) == "OSError"
        assert caught.value.__cause__ is None


def test_a_backend_that_writes_files_is_not_used(monkeypatch):
    class Plain:
        priority = 99

    Plain.__module__ = "keyrings.alt.file"
    monkeypatch.setattr("keyring.backend.get_all_keyring", lambda: [Plain()])
    assert system_store() is None


def test_a_folder_of_its_own_has_secrets_of_its_own(tmp_path, monkeypatch):
    store = MemoryStore()
    monkeypatch.setattr(storage, "system_store", lambda: store)
    storage.vault_for(tmp_path / "usual").set("key", "one")
    storage.vault_for(tmp_path / "other").set("key", "two")
    assert storage.vault_for(tmp_path / "usual").get("key") == "one"
    assert sorted(store.secrets.values()) == ["one", "two"]


@pytest.mark.skipif(sys.platform != "win32", reason="the credential store of Windows")
def test_the_real_store_of_windows(tmp_path):
    """With an invented secret under a name nobody uses, which is deleted again."""
    store = system_store()
    assert type(store).__module__ == "keyring.backends.Windows"
    vault = Vault(f"PolAnon test {secrets.token_hex(8)}", store)
    names = ("history-key", "key-openai", "key-custom")
    try:
        for name in names:
            assert vault.get(name) is None
            vault.set(name, f"invented {name}")
        for name in names:
            assert vault.get(name) == f"invented {name}"
        # The longest key that is taken, with its address, fits.
        longest = json.dumps({"at": "https://api.example.com/v1", "key": "k" * 500})
        vault.set("key-custom", longest)
        assert vault.get("key-custom") == longest
        history = History(tmp_path / "data", vault)
        assert history.save("a", HEAD, BODY)
        history.close()
        again = History(tmp_path / "data", vault)
        assert again.body("a") == BODY
        again.close()
    finally:
        for name in names:
            vault.delete(name)
    for name in names:
        assert vault.get(name) is None


def test_sqlite_overwrites_what_it_deletes(folder, store):
    history = opened(folder, store)
    history.save("a", HEAD, BODY)
    assert history._database.execute("PRAGMA secure_delete").fetchone() == (1,)
    history.close()
