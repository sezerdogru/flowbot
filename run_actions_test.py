"""test.yml workflow'unu workflow_dispatch ile baslatir ve durumu ekranda gosterir."""
import sys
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


def main():
    runner = GitHubActionsRunner(headless=True)
    print("Workflow dosyasi kontrol ediliyor / ekleniyor...")
    runner.ensure_workflow_file(TEST_WORKFLOW)
    print("Workflow tetikleniyor (workflow_dispatch)...")
    result = runner.run(wait=True, timeout=300)
    print(f"Durum: {result['status']}")
    if result.get("run_url"):
        print(f"Calisma URL: {result['run_url']}")
    if result.get("run_id"):
        print(f"Run ID: {result['run_id']}")
    return 0 if result["status"] in ("success", "completed") else 1


if __name__ == "__main__":
    sys.exit(main())
