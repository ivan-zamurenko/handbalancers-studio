"""Private local service credentials. These tests never bootstrap a database."""

import json

import pytest

from tools.local_stack import UnsafeDatabaseTarget


def runtime():
    from tools import local_runtime

    return local_runtime


def test_secrets_are_private_and_stable(tmp_path):
    api = runtime()
    path = tmp_path / "runtime.json"
    with pytest.raises(UnsafeDatabaseTarget):
        api.read_private(path)
    api.create_private(path)
    first = api.read_private(path)
    assert (path.stat().st_mode & 0o777) == 0o600
    assert len(set(first.values())) == len(first) == 4
    with pytest.raises(FileExistsError):
        api.create_private(path)
    if api.read_private(path) != first:
        pytest.fail("Credentials changed on retry")
    path.chmod(0o644)
    with pytest.raises(UnsafeDatabaseTarget):
        api.read_private(path)


def test_refuse_redirect_or_malformed_secrets(tmp_path):
    api = runtime()
    path = tmp_path / "runtime.json"
    api.create_private(path)
    link = tmp_path / "symlink"
    link.symlink_to(path)
    with pytest.raises(UnsafeDatabaseTarget):
        api.read_private(link)
    path.write_text(json.dumps({key: "x';" for key in api.read_private(path)}))
    with pytest.raises(UnsafeDatabaseTarget):
        api.read_private(path)


@pytest.mark.parametrize("profile", ["prod", "staging", "../dev", "", "Dev"])
def test_profile_allowlist(profile):
    with pytest.raises(UnsafeDatabaseTarget):
        runtime().target(profile)


def test_deny_implicit_connection_overrides(monkeypatch):
    monkeypatch.setenv("PGHOSTADDR", "192.0.2.1")
    with pytest.raises(UnsafeDatabaseTarget):
        runtime().target("test")


def test_no_dev_signup():
    with pytest.raises(UnsafeDatabaseTarget):
        runtime().smoke("dev")


def test_unknown_arguments_never_echo_values(monkeypatch, capsys):
    for arguments in [
        ["verify", "test", "--url", "synthetic-marker"],
        ["verify", "synthetic-marker"],
    ]:
        monkeypatch.setattr("sys.argv", ["local_runtime", *arguments])
        with pytest.raises(SystemExit) as exc:
            runtime().main()
        assert exc.value.code == 2
        result = capsys.readouterr()
        assert "synthetic-marker" not in result.out + result.err


def test_migration_file_cannot_be_a_link(tmp_path):
    api = runtime()
    real = tmp_path / "other.json"
    real.write_text(json.dumps({"password": "f" * 64}))
    real.chmod(0o600)
    (tmp_path / "migration_credentials.json").symlink_to(real)
    with pytest.raises(UnsafeDatabaseTarget):
        api.read_migration_password(tmp_path)
