#!/usr/bin/env bash
set +x
set -euo pipefail

key_file=${EISLEDGER_HOST_OPENROUTER_KEY_FILE:-/srv/eisledger-jeff/config/openrouter.key}

usage() {
  printf 'Usage: bash scripts/configure_openrouter_key.sh [--check]\n'
  printf 'Stores Jeff\047s OpenRouter key in %s (or EISLEDGER_HOST_OPENROUTER_KEY_FILE).\n' "$key_file"
}

if [[ ${1:-} == --help ]]; then
  usage
  exit 0
fi
if [[ $# -gt 1 || ( $# -eq 1 && $1 != --check ) ]]; then
  usage >&2
  exit 2
fi
if (( EUID != 0 )); then
  printf 'Run as root so the secret can be installed with the agent user ownership.\n' >&2
  exit 1
fi
if ! command -v curl >/dev/null; then
  printf 'curl is required to validate the key.\n' >&2
  exit 1
fi

if [[ ${1:-} == --check ]]; then
  if [[ ! -s $key_file ]]; then
    printf 'No OpenRouter key found at %s\n' "$key_file" >&2
    exit 1
  fi
  key=$(<"$key_file")
else
  if [[ ! -t 0 ]]; then
    printf 'Enter the key in an interactive terminal.\n' >&2
    exit 1
  fi
  IFS= read -r -s -p 'OpenRouter API key: ' key
  printf '\n'
  if [[ -z $key || $key == *[$'\r\n']* ]]; then
    printf 'The key is empty or contains a newline.\n' >&2
    exit 1
  fi
fi

# curl reads the header from stdin so the key never appears in process arguments.
if ! printf 'Authorization: Bearer %s\n' "$key" |
  curl --fail --silent --show-error --max-time 20 --output /dev/null \
    --header @- https://openrouter.ai/api/v1/key; then
  printf 'OpenRouter did not validate the key; the saved key was not changed.\n' >&2
  exit 1
fi

if [[ ${1:-} == --check ]]; then
  printf 'OpenRouter key is valid.\n'
  exit 0
fi

install -d -m 0700 "$(dirname -- "$key_file")"
umask 077
tmp_file=$(mktemp "${key_file}.tmp.XXXXXXXX")
trap 'rm -f -- "$tmp_file"' EXIT
printf '%s\n' "$key" > "$tmp_file"
chown 10001:10001 "$tmp_file"
chmod 0600 "$tmp_file"
mv -f -- "$tmp_file" "$key_file"
trap - EXIT
printf 'OpenRouter key validated and saved at %s\n' "$key_file"
