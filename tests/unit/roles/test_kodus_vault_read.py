"""Authentication failures must not be treated as an empty bootstrap secret."""
from pathlib import Path

import json

from jinja2 import StrictUndefined
from jinja2.nativetypes import NativeEnvironment
import pytest
import yaml


ROOT = Path(__file__).resolve().parents[3]
TASK = yaml.safe_load((ROOT / 'roles/kodus/tasks/resolve_secrets.yml').read_text())[0]


@pytest.mark.parametrize('rc,stderr,failed', [
    (0, '', False),
    (2, 'No value found at kv/data/platform/kodus/runtime\n', False),
    (2, '\nNo value found at kv/data/platform/kodus/runtime\n', False),
    (2, 'Error reading: Code: 403. Errors: permission denied', True),
    (2, 'Error reading: permission denied\nNo value found at a different path', True),
    (1, 'No value found at kv/data/platform/kodus/runtime', True),
    (2, 'dial tcp: connection refused', True),
    (2, None, True),
])
def test_only_a_missing_record_allows_bootstrap(rc, stderr, failed):
    result = {'rc': rc}
    if stderr is not None:
        result['stderr'] = stderr
    environment = NativeEnvironment(undefined=StrictUndefined)
    predicate = environment.compile_expression(TASK['failed_when'])
    assert predicate(_kodus_vault_get=result) is failed


def test_cli_uses_file_auth_and_hides_credential_output():
    assert 'VAULT_TOKEN' not in TASK['environment']
    assert TASK['no_log'] is True
    assert TASK['become'] is False
    assert TASK['delegate_to'] == 'localhost'


@pytest.mark.parametrize('stdout', ['', '  '])
def test_empty_success_response_cannot_trigger_bootstrap(stdout):
    tasks = yaml.safe_load((ROOT / 'roles/kodus/tasks/resolve_secrets.yml').read_text())
    expression = tasks[1]['ansible.builtin.set_fact']['_kodus_vault_existing']
    environment = NativeEnvironment(undefined=StrictUndefined)
    environment.filters['from_json'] = json.loads
    with pytest.raises(json.JSONDecodeError):
        environment.from_string(expression).render(_kodus_vault_get={'rc': 0, 'stdout': stdout})
