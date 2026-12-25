"""The installed distribution and the import package have distinct names."""

from importlib import metadata

from calm import _version


def test_default_version_queries_only_calm_interface(monkeypatch):
    calls = []

    def version(name):
        calls.append(name)
        return {"calm-interface": "2.0.1", "calm": "0.1.4"}[name]

    monkeypatch.setattr(metadata, "version", version)
    assert _version.get_version() == "2.0.1"
    assert calls == ["calm-interface"]


def test_source_checkout_never_falls_back_to_unrelated_calm(monkeypatch):
    def version(name):
        if name == "calm":
            return "0.1.4"
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "version", version)
    assert _version.get_version() == "0.0.0+unknown"
