"""Credential bootstrap is create-only and never mistakes failed auth for absence."""
from pathlib import Path

from jinja2 import StrictUndefined
from jinja2.nativetypes import NativeEnvironment
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
TASKS = yaml.safe_load((ROOT / 'roles/hashicorp_vault_container/tasks/kv_credential.yml').read_text())
READ = TASKS[1]
WRITE = TASKS[3]


@pytest.mark.parametrize('rc,stderr,failed', [
    (0, '', False),
    (2, 'No value found at kv/data/service/instance/context', False),
    (2, 'Code: 403. permission denied', True),
    (1, 'connection refused', True),
    (1, 'No value found at kv/data/service/instance/context', True),
])
def test_only_a_real_missing_record_allows_bootstrap(rc, stderr, failed):
    predicate = NativeEnvironment(undefined=StrictUndefined).compile_expression(READ['failed_when'])
    assert predicate(_hashicorp_vault_kv_before={'rc': rc, 'stderr': stderr}) is failed


@pytest.mark.parametrize('rc,check,create', [(0, False, False), (2, False, True), (2, True, False)])
def test_existing_records_and_check_mode_never_generate_credentials(rc, check, create):
    env = NativeEnvironment(undefined=StrictUndefined)
    values = {'_hashicorp_vault_kv_before': {'rc': rc}, 'ansible_check_mode': check}
    assert all(env.compile_expression(c)(**values) for c in WRITE['when']) is create
    assert WRITE['community.hashi_vault.vault_kv2_write']['cas'] == 0
    assert 'token' not in WRITE['community.hashi_vault.vault_kv2_write']
    assert WRITE['no_log'] is True
    assert WRITE['become'] is False
    assert WRITE['delegate_to'] == 'localhost'


def test_existing_values_are_asserted_not_rewritten():
    assert TASKS[2]['when'] == '_hashicorp_vault_kv_before.rc == 0'
    assert TASKS[2]['no_log'] is True
    verify = TASKS[4]['block'][1]
    assert any('.data.data ==' in expression for expression in verify['ansible.builtin.assert']['that'])
    assert TASKS[4]['block'][2]['no_log'] is True
    metadata = TASKS[4]['block'][2]['ansible.builtin.command']['argv']
    assert metadata[:4] == ['vault', 'kv', 'metadata', 'patch']


def test_reader_policy_is_one_record_without_write_or_list():
    template = (ROOT / 'roles/hashicorp_vault_container/templates/policies/svc-ci-kv-credential-reader.hcl.j2').read_text()
    rendered = NativeEnvironment().from_string(template).render(item={'credential_path': 'registry/prod/ci-runtime'})
    assert 'path "kv/data/registry/prod/ci-runtime"' in rendered
    assert 'capabilities = ["read"]' in rendered
    assert '*' not in rendered
