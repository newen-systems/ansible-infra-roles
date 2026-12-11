# kodus

## TL;DR

Deploys Kodus Community as a Docker Compose stack and verifies the HTTP listeners.

    ansible-playbook -i inventories/<env>/hosts.yml playbooks/kodus.yml --tags kodus

## Requirements

Install collections before running (repo `requirements.yml`, or ad-hoc):

    ansible-galaxy collection install -r requirements.yml

| Collection | When | Used for |
|---|---|---|
| `community.docker` | always | Compose networks and `docker_compose_v2` |
| `community.hashi_vault` | When Vault write is on | `vault_kv2_write` |

## Key variables

Full list: `defaults/main.yml`. Contract: `meta/argument_specs.yml`.

**Required** = value must be correct for a successful run (defaults often exist).
**Optional** = safe to leave default / empty.
**When X** = required only if that feature is on.

| Req | Variable | Default | Purpose |
|---|---|---|---|
| **Required** | `kodus_web_public_url` | none | HTTPS URL browsers dial |
| **Required** | `kodus_api_public_url` | none | HTTPS URL the CLI dials |
| **Required** | `kodus_hooks_public_url` | none | HTTPS URL git webhooks dial |
| **Required** | `kodus_api_public_hostname` | none | Public API hostname (certs / extra_hosts) |
| Optional | `kodus_web_api_hostname` | `localhost` | NextAuth internal API host (compose DNS, not public TLS) |
| Optional | `kodus_web_api_port` | API port | NextAuth internal API port |
| **Required** | `kodus_git_webhook_url` | none | Advertised git webhook URL |
| **Required** | `kodus_llm_base_url` | none | OpenAI-compatible inference URL |
| **Required** | `kodus_llm_model` | none | Model id at that endpoint |
| Optional | `kodus_llm_aux_models` | `[]` | Extra ids the endpoint must serve (Kodus 2.1.x hardcodes `gpt-5.4-mini` for severity/formatter; 2.2.x does not) |
| Optional | `kodus_blocked_hosts` | `[api.openai.com]` | Names pinned to 127.0.0.1 in every container. Kodus 2.2.4 sends the inference key to `api.openai.com` for embeddings whatever the base URL; the pin makes that fail locally and dedup falls back to lexical |
| Optional | `kodus_code_review_config` | `{}` | Team-global review settings, posted to the API when they differ (`review_settings` tag) |
| Optional | `kodus_repositories` | `[]` | Repositories (integration `full_name`) appended to the review selection (`review_settings` tag) |
| Optional | `kodus_paid_plan_settings` | `[linkedRepositories]` | Keys `review_settings` refuses (Teams/Enterprise only) |
| Optional | `kodus_image_tag` | `2.2.4` | Application image tag |
| Optional | `kodus_vault_write` | `true` | Persist generated secrets |
| Optional | `kodus_stale_review_reset` | `true` | Reset reviews stuck at `in_progress` after deploy (`stale_reviews` tag) |
| Optional | `kodus_stale_review_age_minutes` | `30` | Age (by `updatedAt`) before an `in_progress` row counts as stale |
| Optional | `kodus_stale_review_backup_dir` | `<playbook_dir>/../backups/kodus` | Controller directory for the table dump |
| Optional | `kodus_postgres_container` | `db_kodus_postgres` | PostgreSQL container the reset runs in |

## Minimum configuration

    # group_vars/<inventory_group>.yml
    ---
    kodus_web_public_url: "https://kodus.example.internal"
    kodus_api_public_url: "https://kodus-api.example.internal"
    kodus_hooks_public_url: "https://kodus-hooks.example.internal"
    kodus_api_public_hostname: "kodus-api.example.internal"
    kodus_git_webhook_url: "https://kodus-hooks.example.internal/gitlab/webhook"
    kodus_llm_base_url: "http://192.0.2.21:11434/v1"
    kodus_llm_model: "qwen2.5-coder"

## Usage

    - name: Deploy kodus
      hosts: kodus
      roles:
        - role: kodus
          tags: [kodus]

Run:

    export ANSIBLE_VAULT_PASSWORD=$(cat ~/secrets/vault-password.txt)
    ansible-playbook -i inventories/<env>/hosts.yml playbooks/kodus.yml --tags kodus

## Preconditions

- Docker engine already installed on the host (`roles/docker`).
- HashiCorp Vault reachable from the controller; `~/.vault-token` present.
- Public URLs resolve to this host. TLS is a separate role in the play
  (`nginx_lb` on the same guest), not a shared load-balancer VM.
- The OpenAI-compatible endpoint is reachable from the host.

## Behaviour

- Missing Vault fields are generated once in `resolve_secrets.yml` and merged; existing values are reused.
- `team_key` is never generated here. Write it to Vault after the first UI login.
- Compose file or `.env` changes recreate the stack via handler.
- Worker and webhooks set `RUN_MIGRATIONS=false`; only `api` migrates.
- `review_settings` logs in as the Vault `admin_email`, reads the resolved
  settings, posts `kodus_code_review_config` only if a value differs, then
  re-reads and asserts every declared value is live. Kodus drops unknown keys
  silently, so a typo fails the assert instead of passing. Lists (for example
  `ignorePaths`) replace the stored list.

### Stale review reset (`stale_reviews` tag)

A Kodus container restart drops reviews in flight but leaves their
`automation_execution` rows at `in_progress`. Every later trigger for that merge
request then logs `Code review already in progress` and never reviews. After the
deploy phase and any stack recreate it causes, the role:

1. Fixes a cutoff: the earlier of `kodus_stale_review_age_minutes` ago and the
   start of the `kodus-worker-prod` container, so no row a live worker may own
   is touched. Counts `in_progress` rows last updated before it and reports the
   number. Check mode stops here.
2. If any exist: dumps `automation_execution` with `pg_dump -Fc` to
   a private directory under `kodus_stale_review_tmp_dir` on the host, reads it back with `pg_restore --list`
   (fails without the table data), and fetches it to `kodus_stale_review_backup_dir`
   on the controller with a checksum.
3. Sets those rows to `error` with the message `stale in_progress after kodus restart`,
   using the same fixed cutoff as the count, reports the number, sets the controller
   copy to mode 0600, and removes the host scratch directory.

Database host safety: dump first, read it back,
store it off the host. A dump is taken only on a run that resets rows. The controller
copy is unencrypted review data (merge request numbers, review state and error text),
mode 0600, and stays until the operator deletes it.

Remove this phase when Kodus marks reviews orphaned by a restart itself. Its own
`API_CRON_STALE_REVIEW_WATCHDOG` (image 2.2.4) did not clear the rows on 2026-12-02. A restart outside Ansible (host reboot, `docker restart`) is
not covered until the next converge. To clear stuck reviews on demand:

    ansible-playbook -i inventories/<env>/hosts.yml playbooks/kodus.yml --tags stale_reviews --check  # count only
    ansible-playbook -i inventories/<env>/hosts.yml playbooks/kodus.yml --tags stale_reviews

## Out of scope

- Does not create DNS records or reverse-proxy site entries.
- Does not register a git-provider webhook. On GitLab, `roles/gitlab_project` does
  (see `playbooks/gitlab_projects.yml`).
- Does not enrol the first operator or mint `team_key`.

## Expected result

- Compose project `kodus` is running.
- Web, API `/health`, and webhook listeners answer on `kodus_bind_address`.
- Vault path `platform/kodus/runtime` holds generated credentials and `api_url`.
- With `kodus_code_review_config` set, the team's global review settings match it.

## Tag safety

First run must not use `--tags deploy` alone. `deploy` assumes install, secrets, and configure already wrote `/opt/kodus`.
