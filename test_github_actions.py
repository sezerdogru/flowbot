import os
import pytest
from github_actions import GitHubActionsRunner

TEST_WORKFLOW = """name: Test

on:
  workflow_dispatch:
    inputs:
      environment:
        description: Hedef ortam
        required: true
        default: staging

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Run test
        run: python -c "print('Actions test calismi')"
"""


def _token_valid():
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        return False
    import urllib.request
    req = urllib.request.Request(
        "https://api.github.com/user",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status == 200
    except Exception:
        return False


@pytest.mark.skipif(not _token_valid(), reason="GITHUB_TOKEN gecersiz veya yok")
def test_ensure_workflow_file_created():
    runner = GitHubActionsRunner(headless=True)
    created = runner.ensure_workflow_file(TEST_WORKFLOW)
    assert created is True
    owner, branch = runner.resolve_repo()
    code, body = runner._api(
        "GET",
        f"https://api.github.com/repos/{owner}/{runner.repo_name}"
        f"/contents/.github/workflows/test.yml?ref={branch}",
    )
    assert code == 200, f"Workflow dosyasi repoda bulunamadi: {body[:200]}"


@pytest.mark.skipif(not _token_valid(), reason="GITHUB_TOKEN gecersiz veya yok")
def test_trigger_workflow_dispatch_shows_status(capsys):
    runner = GitHubActionsRunner(headless=True)
    result = runner.run(workflow_content=TEST_WORKFLOW, wait=True, timeout=180)
    # Ekranda goster
    print(f"Workflow durumu: {result['status']}")
    if result.get("run_url"):
        print(f"Calisma URL: {result['run_url']}")
    captured = capsys.readouterr()
    assert "Workflow durumu:" in captured.out
    assert result["status"].lower() in {
        "completed", "failed", "success", "cancelled", "skipped", "neutral", "timeout"
    }
