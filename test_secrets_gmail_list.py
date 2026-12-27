import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.join(ROOT, "proje")
if PROJ not in sys.path:
    sys.path.insert(0, PROJ)

import config  # noqa: E402


def _account_keys():
    names = set()
    emails = {}
    for a in config.ACCOUNTS:
        names.add(a["name"])
        emails[a["email"]] = a["name"]
    return names, emails


def list_gmail_accounts_from_secrets(secrets=None):
    if secrets is None:
        secrets = {}
        raw = os.environ.get("GMAIL_ACCOUNTS")
        if raw:
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                data = None
            if isinstance(data, dict):
                secrets.update(data)
            elif isinstance(data, list):
                for item in data:
                    if isinstance(item, str):
                        secrets[item] = None
                    elif isinstance(item, dict) and "name" in item:
                        secrets[item["name"]] = None
    names, emails = _account_keys()
    result = set()
    for k in secrets:
        if k in names:
            result.add(k)
        elif k in emails:
            result.add(emails[k])
    return sorted(result)


def test_secrets_gmail_accounts_listed():
    secrets = {
        "GITHUB_TOKEN": "ghp_abcdefghijklmnop",
        "Sezer": "x",
        "kaplan": "x",
        "Böyle": "y",
    }
    result = list_gmail_accounts_from_secrets(secrets)
    assert result == ["Sezer", "kaplan"]
    for v in secrets.values():
        if v:
            assert v not in result


def test_env_secrets(monkeypatch):
    monkeypatch.setenv("GMAIL_ACCOUNTS", json.dumps(["Sezer", "kaplan"]))
    result = list_gmail_accounts_from_secrets()
    assert result == ["Sezer", "kaplan"]


def test_all_accounts_from_secrets():
    secrets = {a["name"]: "x" for a in config.ACCOUNTS}
    result = list_gmail_accounts_from_secrets(secrets)
    expected = sorted(a["name"] for a in config.ACCOUNTS)
    assert result == expected


def test_no_secrets():
    result = list_gmail_accounts_from_secrets({})
    assert result == []
