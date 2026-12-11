# Ansible Environment Unlock Functions

Shell functions to set credentials via environment variables instead of storing them on disk. Prompts once per session with hidden input.

## Ansible Vault (`unlock-ansible`)

### Setup

#### 1. Add the shell function to your shell profile

The `unlock-ansible` function prompts for the password once and caches it in `ANSIBLE_VAULT` for the rest of your shell session. This is the recommended approach — it avoids re-prompting on every playbook run and ensures a wrong password is caught early on the first run rather than silently cached.

**Zsh** (`~/.zshrc`):

```zsh
unlock-ansible() {
  read -rs 'pw?Vault Password: '
  echo
  export ANSIBLE_VAULT="$pw"
  echo "ANSIBLE_VAULT set for this shell session"
}
```

**Bash** (`~/.bashrc`):

```bash
unlock-ansible() {
  read -rsp 'Vault Password: ' pw
  echo
  export ANSIBLE_VAULT="$pw"
  echo "ANSIBLE_VAULT set for this shell session"
}
```

#### 2. Copy the password script into your Ansible project

```bash
cp vault-env-client.sh /path/to/your/ansible/scripts/
chmod +x /path/to/your/ansible/scripts/vault-env-client.sh
```

#### 3. Update `ansible.cfg`

```ini
[defaults]
vault_password_file = scripts/vault-env-client.sh
```

### Usage

```bash
# Set the password once per session (hidden input)
unlock-ansible

# Run as many playbooks as needed — no further prompts
ansible-playbook playbooks/first.yml
ansible-playbook playbooks/second.yml
```

If you forget to run `unlock-ansible`, the script will prompt interactively as a fallback. However, this prompts on every playbook run since the password can't be cached back into the parent shell from a subprocess.

### How It Works

- `unlock-ansible` prompts once and exports `ANSIBLE_VAULT` for the shell session
- `ansible.cfg` points `vault_password_file` at `vault-env-client.sh`
- Ansible calls the script, which echoes `$ANSIBLE_VAULT` back
- If the variable is unset, the script falls back to an interactive prompt via `/dev/tty`

---

## Hypervisor dynamic inventory credentials

The shell function for the hypervisor dynamic-inventory credentials lives in the README of `inventories/vmware`.

---

## Notes

- Credentials live only in the shell session's environment — not on disk
- Closing the terminal clears all variables
- Run `unlock-ansible` together with the hypervisor inventory function to unlock both in one session.
