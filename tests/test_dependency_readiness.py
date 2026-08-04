from __future__ import annotations

import shutil
import subprocess

import pytest
import yaml

from edc_translation import dependency_readiness as readiness


def test_standalone_jwt_identity_fails_closed_until_complete() -> None:
    probe = readiness.probe_identity_configuration({"EDC_AUTH_MODE": "standalone_jwt"})

    assert probe == {
        "required": True,
        "ok": False,
        "detail": "configuration_incomplete",
    }
    assert "secret" not in str(probe).lower()


def test_standalone_jwt_readiness_does_not_claim_or_require_ldap() -> None:
    env = {
        "EDC_AUTH_MODE": "standalone_jwt",
        "EDC_JWT_SECRET": "jwt-secret",
        "EDC_LDAP_URL": "ldaps://directory.example.test",
        "EDC_LDAP_USER_SEARCH_BASE": "ou=users,dc=example,dc=test",
        "EDC_LDAP_GROUP_SEARCH_BASE": "ou=groups,dc=example,dc=test",
        "EDC_LDAP_BIND_DN": "cn=reader,dc=example,dc=test",
        "EDC_LDAP_BIND_PASSWORD": "bind-secret",
    }

    expected = {
        "required": True,
        "ok": True,
        "detail": "standalone_jwt_configured_non_external",
    }
    assert readiness.probe_identity_configuration(env) == expected
    env["EDC_LDAP_URL"] = "ldap://directory.example.test"
    assert readiness.probe_identity_configuration(env) == expected


def test_retired_jwt_ldap_readiness_fails_even_with_directory_shaped_config() -> None:
    assert readiness.probe_identity_configuration(
        {
            "EDC_AUTH_MODE": "jwt_ldap",
            "EDC_JWT_SECRET": "jwt-secret",
            "EDC_LDAP_URL": "ldaps://directory.example.test",
            "EDC_LDAP_BIND_DN": "configured",
            "EDC_LDAP_BIND_PASSWORD": "configured",
        }
    ) == {
        "required": True,
        "ok": False,
        "detail": "legacy_mode_never_implemented_ldap_bind",
    }


def test_standalone_jwt_compatibility_argument_cannot_promote_ldap() -> None:
    env = {"EDC_AUTH_MODE": "standalone_jwt", "EDC_JWT_SECRET": "jwt-secret"}

    assert readiness.probe_identity_configuration(env, require_ldap=False) == {
        "required": True,
        "ok": True,
        "detail": "standalone_jwt_configured_non_external",
    }
    assert readiness.probe_identity_configuration(env, require_ldap=True) == (
        readiness.probe_identity_configuration(env, require_ldap=False)
    )


@pytest.mark.parametrize("mode", ["disabled", "static", "standalone_jwt"])
@pytest.mark.parametrize(
    "environment",
    ["staging", "approved_staging", "production", "offline-render-nonproof"],
)
def test_local_only_identity_modes_are_never_ready_in_nonlocal_environments(
    mode: str, environment: str
) -> None:
    probe = readiness.probe_identity_configuration(
        {
            "EDC_AUTH_MODE": mode,
            "EDC_DEPLOYMENT_ENV": environment,
            "EDC_JWT_SECRET": "configured",
            "EDC_STATIC_API_TOKEN_HASH": "configured",
        }
    )

    assert probe == {
        "required": True,
        "ok": False,
        "detail": "local_only_auth_mode_rejected_nonlocal",
    }


def test_required_dependencies_fail_closed_when_configuration_missing() -> None:
    ready, probes = readiness.evaluate_runtime_dependencies(
        {}, require_postgres=True, require_kafka=True
    )

    assert ready is False
    assert readiness.public_checks(probes) == {
        "postgres": "unavailable",
        "kafka": "unavailable",
    }


def test_probe_failures_return_only_error_class(monkeypatch) -> None:
    secret_dsn = "postgresql://admin:top-secret@db.invalid/translation"

    def fail_connect(*_args, **_kwargs):
        raise RuntimeError(f"could not connect to {secret_dsn}")

    monkeypatch.setattr("edc_translation.postgres_backend.connect", fail_connect)
    probe = readiness.probe_postgres(secret_dsn)

    assert probe["ok"] is False
    assert probe["detail"] == "probe_failed:RuntimeError"
    assert secret_dsn not in str(probe)


def test_postgres_probe_uses_bounded_supported_connection_arguments(monkeypatch) -> None:
    calls: list[tuple[str, bool, int, int]] = []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def execute(self, query: str) -> None:
            assert query == "SELECT 1"

        def fetchone(self):
            return (1,)

    class Connection:
        closed = False

        def cursor(self):
            return Cursor()

        def close(self) -> None:
            self.closed = True

    connection = Connection()

    def strict_connect(
        dsn: str,
        *,
        autocommit: bool,
        connect_timeout_seconds: int,
        statement_timeout_ms: int,
    ) -> Connection:
        calls.append(
            (dsn, autocommit, connect_timeout_seconds, statement_timeout_ms)
        )
        return connection

    monkeypatch.setattr("edc_translation.postgres_backend.connect", strict_connect)

    assert readiness.probe_postgres("postgresql://db/translation") == {
        "required": True,
        "ok": True,
        "detail": "query_ok",
    }
    assert calls == [
        (
            "postgresql://db/translation",
            True,
            readiness.POSTGRES_TIMEOUT_SECONDS,
            readiness.POSTGRES_STATEMENT_TIMEOUT_MS,
        )
    ]
    assert connection.closed is True


def test_postgres_probe_accepts_production_mapping_rows(monkeypatch) -> None:
    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def execute(self, _query: str) -> None:
            return None

        def fetchone(self):
            return {"?column?": 1}

    class Connection:
        def cursor(self):
            return Cursor()

        def close(self) -> None:
            return None

    monkeypatch.setattr(
        "edc_translation.postgres_backend.connect", lambda *_args, **_kwargs: Connection()
    )

    assert readiness.probe_postgres("postgresql://db/translation")["ok"] is True


def test_kafka_probe_requires_completed_adapter_start_and_closes(monkeypatch) -> None:
    events: list[str] = []

    class FakeTransport:
        def __init__(self, **kwargs):
            assert kwargs["bootstrap_servers"] == "broker.internal:9092"
            assert kwargs["operation_timeout_seconds"] == readiness.KAFKA_TIMEOUT_SECONDS

        def start(self) -> None:
            events.append("started")

        def close(self) -> None:
            events.append("closed")

    monkeypatch.setattr(
        "edc_translation.kafka_backend.AiokafkaSyncTransport", FakeTransport
    )

    probe = readiness.probe_kafka("broker.internal:9092")

    assert probe == {"required": True, "ok": True, "detail": "broker_handshake_ok"}
    assert events == ["started", "closed"]


def test_static_auth_helm_profile_does_not_require_ldap() -> None:
    helm = shutil.which("helm")
    if helm is None:
        pytest.skip("helm is not installed")

    rendered = subprocess.run(
        [
            helm,
            "template",
            "static-auth",
            "helm/edc-translation",
            "--set",
            "auth.mode=static",
            "--set",
            "auth.existingSecret=static-auth-secret",
            "--set",
            "mcp.enabled=true",
            "--set",
            "translation.smoke.autoRoute.enabled=true",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout

    assert "EDC_AUTH_MODE" in rendered
    assert 'value: "static"' in rendered
    assert rendered.count("EDC_STATIC_API_TOKEN_HASH") == 3
    assert 'name: "static-auth-secret"' in rendered
    assert 'key: "static-api-token-hash"' in rendered
    for jwt_or_ldap_name in (
        "EDC_JWT_SECRET",
        "EDC_LDAP_URL",
        "EDC_LDAP_USER_SEARCH_BASE",
        "EDC_LDAP_GROUP_SEARCH_BASE",
        "EDC_LDAP_BIND_DN",
        "EDC_LDAP_BIND_PASSWORD",
    ):
        assert jwt_or_ldap_name not in rendered


def test_static_auth_helm_profile_fails_closed_without_secret() -> None:
    helm = shutil.which("helm")
    if helm is None:
        pytest.skip("helm is not installed")

    rendered = subprocess.run(
        [
            helm,
            "template",
            "static-auth",
            "helm/edc-translation",
            "--set",
            "auth.mode=static",
        ],
        capture_output=True,
        text=True,
    )

    assert rendered.returncode != 0
    assert "auth.existingSecret is required when auth.mode=static" in rendered.stderr


@pytest.mark.parametrize("values_file", ["values-staging.yaml", "values-production.yaml"])
def test_standalone_jwt_mcp_render_is_runtime_inert_outside_local(
    values_file: str,
) -> None:
    helm = shutil.which("helm")
    if helm is None:
        pytest.skip("helm is not installed")

    command = [
            helm,
            "template",
            "standalone-jwt",
            "helm/edc-translation",
            "-f",
            f"helm/edc-translation/{values_file}",
            "--set",
            "cnpg.backups.volumeSnapshot.offlineRenderValidation=true",
        ]
    if values_file == "values-production.yaml":
        command.extend(
            [
                "--set",
                "auth.offlineRenderNonProof=true",
                "--set",
                "platform.environment=offline-render-nonproof",
                "--set",
                "auth.mode=standalone_jwt",
            ]
        )
    rendered = subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    documents = [value for value in yaml.safe_load_all(rendered) if value]
    mcp = next(
        value
        for value in documents
        if value.get("kind") == "Deployment"
        and value["metadata"]["name"].endswith("-mcp")
    )
    entries = mcp["spec"]["template"]["spec"]["containers"][0]["env"]
    names = {entry["name"] for entry in entries}
    env = {
        entry["name"]: (
            str(entry["value"])
            if "value" in entry
            else "configured-secret-reference"
        )
        for entry in entries
    }

    assert env["EDC_AUTH_MODE"] == "standalone_jwt"
    assert "EDC_JWT_SECRET" in names
    assert not names.intersection(
        {
            "EDC_LDAP_URL",
            "EDC_LDAP_USER_SEARCH_BASE",
            "EDC_LDAP_GROUP_SEARCH_BASE",
            "EDC_LDAP_BIND_DN",
            "EDC_LDAP_BIND_PASSWORD",
        }
    )
    for require_ldap in (False, True):
        probe = readiness.probe_identity_configuration(
            env, require_ldap=require_ldap
        )
        assert probe["ok"] is False
        assert probe["detail"] == "local_only_auth_mode_rejected_nonlocal"
    if values_file == "values-production.yaml":
        assert env["EDC_DEPLOYMENT_ENV"] == "offline-render-nonproof"
    else:
        assert env["EDC_DEPLOYMENT_ENV"] == "approved_staging"


def test_static_identity_readiness_matches_runtime_configuration() -> None:
    assert readiness.probe_identity_configuration(
        {"EDC_AUTH_MODE": "static"}
    ) == {
        "required": True,
        "ok": False,
        "detail": "configuration_incomplete",
    }
    assert readiness.probe_identity_configuration(
        {
            "EDC_AUTH_MODE": "static",
            "EDC_STATIC_API_TOKEN_HASH": "redacted-hash",
        }
    ) == {
        "required": True,
        "ok": True,
        "detail": "configuration_complete",
    }
