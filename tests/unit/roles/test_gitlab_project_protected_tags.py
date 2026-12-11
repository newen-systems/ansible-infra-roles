"""Run the real Ansible tag resource against a disposable GitLab API fixture."""
import copy
import http.server
import json
import os
from pathlib import Path
import subprocess
import threading

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def tag_api():
    state = {"tags": [], "posts": [], "next_page": ""}

    class Handler(http.server.BaseHTTPRequestHandler):
        def respond(self, code, data):
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("X-Next-Page", state["next_page"])
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

        def do_GET(self):
            assert self.headers["PRIVATE-TOKEN"] == "fixture-only"
            self.respond(200, state["tags"])

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state["posts"].append(body)
            rule = {"name": body["name"], "create_access_levels": [{"access_level": body["create_access_level"]}]}
            state["tags"].append(rule)
            self.respond(201, rule)

        def log_message(self, *_args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield state, server.server_port
    finally:
        server.shutdown()
        server.server_close()


def run_role(tmp_path, port, check=False):
    play = [{"hosts": "localhost", "connection": "local", "gather_facts": False,
             "vars": {"gitlab_project_api_url": f"http://127.0.0.1:{port}/api/v4",
                      "gitlab_project_token": "fixture-only",
                      "gitlab_project_tag_protection": {"key": "platform/runtime", "value": ["v*"]}},
             "tasks": [{"ansible.builtin.include_role": {"name": "gitlab_project", "tasks_from": "protected_tags"}}]}]
    path = tmp_path / "play.yml"
    path.write_text(yaml.safe_dump(play))
    config = tmp_path / "ansible.cfg"
    config.write_text("[defaults]\nroles_path=" + str(ROOT / "roles") + "\n")
    env = {**os.environ, "ANSIBLE_CONFIG": str(config), "ANSIBLE_NOCOLOR": "1"}
    command = ["ansible-playbook", "-i", "localhost,", str(path)]
    if check:
        command.append("--check")
    return subprocess.run(command, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60, check=False)


def test_create_is_idempotent_and_preserves_other_rules(tmp_path, tag_api):
    state, port = tag_api
    other = {"name": "stable-*", "create_access_levels": [{"access_level": 40}]}
    state["tags"].append(copy.deepcopy(other))
    first = run_role(tmp_path, port)
    assert first.returncode == 0, first.stdout + first.stderr
    assert state["posts"] == [{"name": "v*", "create_access_level": 40}]
    assert state["tags"][0] == other
    second = run_role(tmp_path, port)
    assert second.returncode == 0, second.stdout + second.stderr
    assert len(state["posts"]) == 1
    assert "changed=0" in second.stdout


@pytest.mark.parametrize("access", [{"access_level": 30}, {"access_level": 40, "deploy_key_id": 7}])
def test_conflicting_existing_protection_fails_without_rewriting(tmp_path, tag_api, access):
    state, port = tag_api
    state["tags"] = [{"name": "v*", "create_access_levels": [access]}]
    before = copy.deepcopy(state["tags"])
    result = run_role(tmp_path, port)
    assert result.returncode != 0
    assert state["posts"] == []
    assert state["tags"] == before


def test_incomplete_api_results_fail_before_mutation(tmp_path, tag_api):
    state, port = tag_api
    state["next_page"] = "2"
    result = run_role(tmp_path, port)
    assert result.returncode != 0
    assert state["posts"] == []


def test_check_mode_does_not_create_protection(tmp_path, tag_api):
    state, port = tag_api
    result = run_role(tmp_path, port, check=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert state["posts"] == []
    assert state["tags"] == []
