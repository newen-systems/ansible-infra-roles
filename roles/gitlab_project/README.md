# gitlab_project

Keeps project settings and webhooks on a GitLab instance at declared values,
through the REST API. Reads first, writes only what differs, re-reads and asserts.

    ansible-playbook -i inventories/<env>/hosts.yml playbooks/gitlab_projects.yml --tags gitlab_project

## Variables

| Req | Variable | Default | Purpose |
|---|---|---|---|
| **Required** | `gitlab_project_api_url` | `""` | API base, ending in `/api/v4` |
| **Required** | `gitlab_project_token` | `""` | Token with `api` scope, Maintainer on every project |
| Optional | `gitlab_project_projects` | `[]` | Full paths (`group/project`) |
| Optional | `gitlab_project_settings` | `{}` | Attributes for `PUT /projects/:id`; only these keys are compared |
| Optional | `gitlab_project_hooks` | `[]` | Hooks matched by `url`; keys as for `POST/PUT /projects/:id/hooks` |
| Optional | `gitlab_project_runner_assignments` | `{}` | Full project paths mapped to existing runner IDs; additive only |
| Optional | `gitlab_project_protected_tags` | `{}` | Project paths mapped to tag patterns; creates Maintainer-only rules, preserves existing rules |
| Optional | `gitlab_project_enabled` | `true` | Role enable gate |

## Minimum configuration

    gitlab_project_api_url: "https://git.example.internal/api/v4"
    gitlab_project_token: "{{ lookup('community.hashi_vault.hashi_vault', 'secret=kv/data/apps/gitlab/runtime:token') }}"
    gitlab_project_projects: [group/app]
    gitlab_project_settings:
      only_allow_merge_if_all_discussions_are_resolved: true
    gitlab_project_hooks:
      - url: "https://hooks.example.internal/gitlab/webhook"
        merge_requests_events: true
        note_events: true

## Behaviour

- API calls run on the controller (`delegate_to: localhost`).
- Settings and hooks not declared are left alone. The role never deletes a hook.
- Declared project runners are added when missing; existing assignments are preserved.
- `--tags protected_tags` reconciles only declared tag patterns. Existing conflicting access rules fail verification; the role never deletes or weakens them. Check mode reads without creating tags or protection.
- A hook's `token` cannot be read back, so it is sent when the hook is created
  and never compared. Rotating it means deleting the hook and re-running.
- Each project is checked after writing; a value GitLab did not store fails the run.

## Expected result

Every listed project carries the declared settings and one hook per declared `url`
with the declared flags. A second run reports `changed=0`.
