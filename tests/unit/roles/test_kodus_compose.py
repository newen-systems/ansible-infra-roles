"""Kodus Compose/env templates stay self-hosted and env-agnostic."""
from __future__ import annotations

from pathlib import Path

ROLE = Path(__file__).resolve().parents[3] / "roles" / "kodus"


def test_secrets_file_is_tracked_name() -> None:
    tasks = ROLE / "tasks"
    assert (tasks / "resolve_secrets.yml").is_file()
    assert not (tasks / "secrets.yml").exists()
    assert not (tasks / "credentials.yml").exists()
    main = (tasks / "main.yml").read_text(encoding="utf-8")
    assert "import_tasks: resolve_secrets.yml" in main
    assert "import_tasks: secrets.yml" not in main
    assert "import_tasks: credentials.yml" not in main


def test_compose_template_is_self_hosted() -> None:
    text = (ROLE / "templates" / "docker-compose.yml.j2").read_text(encoding="utf-8")
    assert "kodus.io" not in text
    assert "WORKER_ROLE=analytics" not in text
    assert "profiles:" not in text
    assert "RUN_MIGRATIONS=false" in text
    assert "kodus_bind_address" in text
    assert "kodus_extra_hosts" in text
    assert '"5432"' not in text
    assert '"27017"' not in text
    assert '"5672"' not in text
    assert "docker-entrypoint-initdb.d" not in text


def test_env_template_disables_vendor_cloud_and_telemetry() -> None:
    text = (ROLE / "templates" / "env.j2").read_text(encoding="utf-8")
    assert "api.kodus.io" not in text
    assert "KODUS_TELEMETRY_DISABLED={{ kodus_telemetry_disabled | lower }}" in text
    assert "API_OPENAI_FORCE_BASE_URL={{ kodus_llm_base_url }}" in text
    assert "API_GITLAB_CODE_MANAGEMENT_WEBHOOK={{ kodus_git_webhook_url }}" in text
    assert "kodus_runtime.jwt_secret" in text
    assert "WEB_HOSTNAME_API={{ kodus_web_api_hostname }}" in text
    assert "WEB_PORT_API={{ kodus_web_api_port }}" in text
    assert "WEB_PORT_API=443" not in text
    assert "WEB_HOSTNAME_API={{ kodus_api_public_hostname }}" not in text
    for cron in (
        "API_CRON_SYNC_CODE_REVIEW_REACTIONS",
        "API_CRON_KODY_LEARNING",
        "API_CRON_CHECK_IF_PR_SHOULD_BE_APPROVED",
        "API_CRON_SPEND_LIMIT_ALERT",
        "API_CRON_CLASSIFY_ORPHANED_SESSIONS",
        "API_CRON_STALE_REVIEW_WATCHDOG",
        "API_CRON_PRUNE_LICENSE_SEATS",
        "API_CRON_SSO_TEST_SESSION_CLEANUP",
    ):
        assert cron in text


def test_verify_does_not_follow_tls_redirects() -> None:
    text = (ROLE / "tasks" / "verify.yml").read_text(encoding="utf-8")
    assert "follow_redirects: none" in text
    assert "_kodus_verify_delegate" in text
    assert "http://kodus-api:{{ kodus_api_port }}/health" in text


def test_defaults_do_not_name_an_llm_product_or_estate() -> None:
    text = (ROLE / "defaults" / "main.yml").read_text(encoding="utf-8")
    assert "ollama" not in text.lower()
    assert 'kodus_llm_base_url: ""' in text
    assert 'kodus_web_public_url: ""' in text
    assert "kodus_web_api_hostname: localhost" in text
    assert "kodus_web_api_port:" in text


def test_blocked_hosts_pin_every_app_container_to_loopback() -> None:
    import yaml

    from _templating import render_file

    defaults = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text(encoding="utf-8"))
    scope = {**defaults, "ansible_host": "192.0.2.10", "kodus_extra_hosts": ["kodus.example:host-gateway"],
             "kodus_runtime": {k: "x" for k in ("rabbitmq_password", "postgres_password", "mongodb_password")}}
    compose = yaml.safe_load(render_file(ROLE / "templates" / "docker-compose.yml.j2", scope))
    for name in ("kodus-web", "api", "worker", "webhooks", "kodus-mcp-manager"):
        hosts = compose["services"][name]["extra_hosts"]
        assert "api.openai.com:127.0.0.1" in hosts, name
        assert "kodus.example:host-gateway" in hosts, name
    compose = yaml.safe_load(render_file(ROLE / "templates" / "docker-compose.yml.j2",
                                         {**scope, "kodus_blocked_hosts": [], "kodus_extra_hosts": []}))
    assert "extra_hosts" not in compose["services"]["worker"]
