#!/usr/bin/env bash
set -Eeuo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [[ ! -f .env ]]; then
  echo "Deployment aborted: .env is missing from the repository root." >&2
  exit 1
fi

for command in python3 sudo; do
  if ! command -v "$command" >/dev/null 2>&1; then
    echo "Deployment aborted: required command '$command' is unavailable." >&2
    exit 1
  fi
done

if ! command -v curl >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y ca-certificates curl gnupg
fi

if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y ca-certificates curl gnupg
  sudo install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg |
    sudo gpg --dearmor --yes -o /etc/apt/keyrings/docker.gpg
  sudo chmod a+r /etc/apt/keyrings/docker.gpg
  . /etc/os-release
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" |
    sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
sudo systemctl enable --now docker

metadata_token="$(curl --fail --silent --show-error --max-time 5 \
  -X PUT http://169.254.169.254/latest/api/token \
  -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')"
public_host="$(curl --fail --silent --show-error --max-time 5 \
  -H "X-aws-ec2-metadata-token: ${metadata_token}" \
  http://169.254.169.254/latest/meta-data/public-ipv4)"

if [[ ! "$public_host" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]]; then
  echo "Deployment aborted: EC2 public IPv4 metadata was unavailable." >&2
  exit 1
fi

python3 - "$public_host" <<'PY'
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit, urlunsplit

env_path = Path(".env")
env: dict[str, str] = {}
for line in env_path.read_text(encoding="utf-8").splitlines():
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        continue
    if stripped.startswith("export "):
        stripped = stripped[7:].lstrip()
    match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", stripped)
    if not match:
        continue
    key, value = match.groups()
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1]
    elif " #" in value:
        value = value.split(" #", 1)[0].rstrip()
    env[key] = value

required = (
    "DATABASE_URL",
    "SIMULATOR_DATABASE_URL",
    "LIVEKIT_URL",
    "LIVEKIT_API_KEY",
    "LIVEKIT_API_SECRET",
    "GOOGLE_API_KEY",
)
missing = [key for key in required if not env.get(key, "").strip()]
if missing:
    raise SystemExit("Deployment aborted: required .env values are empty or missing: " + ", ".join(missing))


def parse_database_url(name: str) -> tuple[object, str, str, str]:
    parsed = urlsplit(env[name])
    if not parsed.scheme.startswith("postgresql") or not parsed.hostname or not parsed.path.strip("/"):
        raise SystemExit(f"Deployment aborted: {name} must be a PostgreSQL URL with a database name.")
    username = unquote(parsed.username or "")
    password = unquote(parsed.password or "")
    database = unquote(parsed.path.lstrip("/"))
    if not username or not password:
        raise SystemExit(f"Deployment aborted: {name} must include a database user and password.")
    return parsed, username, password, database


def internal_url(name: str, host: str, port: int) -> str:
    parsed, username, password, _ = parse_database_url(name)
    credentials = f"{quote(username, safe='')}:{quote(password, safe='')}@"
    return urlunsplit((parsed.scheme, f"{credentials}{host}:{port}", parsed.path, parsed.query, parsed.fragment))


main_db, main_user, main_password, main_name = parse_database_url("DATABASE_URL")
sim_db, sim_user, sim_password, sim_name = parse_database_url("SIMULATOR_DATABASE_URL")
public_host = sys.argv[1]
values = {
    "MIRA_PUBLIC_HOST": public_host,
    "MIRA_WEB_ORIGIN": f"http://{public_host}:3000",
    "MIRA_DATABASE_URL": internal_url("DATABASE_URL", "postgres", 5432),
    "MIRA_SIMULATOR_DATABASE_URL": internal_url("SIMULATOR_DATABASE_URL", "simulator-postgres", 5432),
    "MIRA_POSTGRES_USER": main_user,
    "MIRA_POSTGRES_PASSWORD": main_password,
    "MIRA_POSTGRES_DB": main_name,
    "MIRA_SIMULATOR_POSTGRES_USER": sim_user,
    "MIRA_SIMULATOR_POSTGRES_PASSWORD": sim_password,
    "MIRA_SIMULATOR_POSTGRES_DB": sim_name,
}

def quote_compose(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n") + "'"

runtime_path = Path(".env.runtime")
runtime_path.write_text(
    "".join(f"{key}={quote_compose(value)}\n" for key, value in values.items()),
    encoding="utf-8",
)
os.chmod(runtime_path, 0o600)
PY

sudo docker compose --env-file .env.runtime -f docker-compose.prod.yml \
  --parallel 1 up -d --build --remove-orphans

sudo docker compose --env-file .env.runtime -f docker-compose.prod.yml ps
