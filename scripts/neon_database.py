"""Wire the selected Neon project's database URL into the owner's ignored .env."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def call(cli, profile, *args):
    result = subprocess.run(
        [cli, *args, "--profile", profile], check=False, capture_output=True, text=True, timeout=60,
    )
    if result.returncode:
        raise ValueError(f"Neon CLI returned exit code {result.returncode}; check the profile and project access.")
    return result.stdout


def project_metadata(args):
    payload = json.loads(call(args.cli, args.profile, "projects", "get", args.project_id, "-o", "json"))
    project = payload.get("project", payload)
    if project.get("id") != args.project_id or project.get("org_id") != args.org_id:
        raise ValueError("The returned Neon project or organization does not match the requested identifiers.")
    return project


def database_url(args):
    result = call(
        args.cli, args.profile, "connection-string", "--project-id", args.project_id,
        "--endpoint-type", "read_write", "--ssl", "require",
    )
    matches = re.findall(r"postgres(?:ql)?://[^\s'\"]+", result)
    if len(matches) != 1:
        raise ValueError("Neon did not return exactly one database URL.")
    value = matches[0]
    parsed = urlsplit(value)
    if (
        not parsed.hostname or not parsed.hostname.endswith(".neon.tech")
        or not parsed.username or not parsed.password
        or parse_qs(parsed.query).get("sslmode") != ["require"]
        or any(char in value for char in "\r\n'\\")
    ):
        raise ValueError("The Neon URL did not have the expected host, credentials and TLS settings.")
    return value


def write_env(value):
    if subprocess.run(["git", "check-ignore", "-q", ".env"], cwd=ROOT, check=False).returncode:
        raise ValueError("The project's .env is not ignored by Git.")
    env = ROOT / ".env"
    previous = env.read_text() if env.exists() else ""
    if any(
        line.split("=", 1)[1].strip().strip("'\"") not in ("", value)
        for line in previous.splitlines() if re.match(r"^\s*(?:export\s+)?DATABASE_URL\s*=", line)
    ):
        raise ValueError("A different DATABASE_URL is already configured. Existing credentials were preserved.")
    settings = [
        line for line in previous.splitlines()
        if not re.match(r"^\s*(?:export\s+)?DATABASE_URL\s*=", line)
    ]
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=ROOT, prefix=".env.", delete=False,
    ) as handle:
        handle.write("\n".join([*settings, f"DATABASE_URL='{value}'"]) + "\n")
    os.replace(handle.name, env)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", default="neon")
    parser.add_argument("--profile", required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--org-id", required=True)
    args = parser.parse_args()
    try:
        project_metadata(args)
        write_env(database_url(args))
    except (subprocess.SubprocessError, OSError, ValueError, AttributeError, KeyError) as error:
        if type(error) is ValueError:
            print(str(error))
        else:
            print(f"Neon wiring did not complete ({type(error).__name__}).")
        return 1
    print(f"Neon project {args.project_id} verified and written to the ignored .env.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
