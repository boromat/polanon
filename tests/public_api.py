"""The public API as data: every name, and the parameters of what can be called.

Run on a release, it writes the file ``test_api_compatibility.py`` compares the code with::

    git archive v0.5.2 polanon | tar x -C /tmp/release
    PYTHONPATH=/tmp/release python tests/public_api.py > tests/public_api_0_5_2.json
"""

import enum
import importlib
import inspect
import json
import sys

#: The modules the READMEs, llms.txt and docs/EXTENSION_API.md import from, but for the Haystack
#: components, whose framework is not installed everywhere.
MODULES = (
    "polanon",
    "polanon.docs",
    "polanon.gateway.app",
    "polanon.guards.arbiter",
    "polanon.guards.ner",
    "polanon.judge",
    "polanon.keyfile",
    "polanon.policy",
    "polanon.report",
)


def parameters(function):
    """Each parameter as [name, kind, default], the default None for one that has to be given."""
    return [
        [name, one.kind.name, None if one.default is one.empty else shown(one.default)]
        for name, one in inspect.signature(function).parameters.items()
        if name not in ("self", "cls")
    ]


def shown(default):
    """A default as text that is the same on every machine and in every process."""
    if callable(default) or "<factory>" in repr(default):
        return "<factory>"
    return str(default) if isinstance(default, str) else repr(default)


def described(value):
    """What of a public name a caller relies on."""
    if inspect.isclass(value):
        if issubclass(value, BaseException):
            return {"bases": [base.__name__ for base in value.__mro__ if base is not object]}
        # The signature of an Enum is Python's own, and differs between its versions.
        entry = {} if issubclass(value, enum.Enum) else {"parameters": parameters(value)}
        entry["members"] = {
            name: parameters(getattr(value, name)) if callable(getattr(value, name)) else None
            for name in sorted(vars(value))
            if not name.startswith("_")
        }
        return entry
    if inspect.isfunction(value):
        return {"parameters": parameters(value)}
    return {}


def names_of(module):
    """The names a module lists in ``__all__``, or else the ones defined in it."""
    listed = getattr(module, "__all__", None)
    if listed is not None:
        return sorted(listed)
    return sorted(
        name
        for name, value in vars(module).items()
        if not name.startswith("_")
        and (
            getattr(value, "__module__", None) == module.__name__
            or (name.isupper() and not inspect.ismodule(value))
        )
    )


def snapshot():
    """Every public name of :data:`MODULES`."""
    api = {}
    for name in MODULES:
        module = importlib.import_module(name)
        api[name] = {key: described(getattr(module, key)) for key in names_of(module)}
    return api


if __name__ == "__main__":
    json.dump(snapshot(), sys.stdout, indent=1, ensure_ascii=False, sort_keys=True)
    sys.stdout.write("\n")
