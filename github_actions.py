import os
import json
import time
import base64
import urllib.request
import urllib.error
from typing import Optional, Tuple, Dict, Any


class GitHubActionsRunner:
    def __init__(self, headless=True, storage_state=None, repo_name="flow-bulut-test", token=None):
        self.headless = headless
        self.storage_state = storage_state
        self.repo_name = repo_name
        self.token = token or os.getenv("GITHUB_TOKEN")
        self._resolved = None
        self.repo_owner = None
        self.repo_branch = None

    def _whoami(self):
        if not self.token:
            return None
        code, body = self._api("GET", "https://api.github.com/user")
        if code == 200:
            try:
                return json.loads(body).get("login")
            except Exception:
                pass
        return None

    def _api(self, method, url, **kwargs):
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "github-actions-runner",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        data = None
        if "json" in kwargs and kwargs["json"] is not None:
            data = json.dumps(kwargs["json"]).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                return resp.status, body
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode("utf-8", errors="replace")
            except Exception:
                body = ""
            return e.code, body
        except Exception as e:
            return -1, str(e)

    def resolve_repo(self) -> Tuple[str, str]:
        if self._resolved:
            return self._resolved
        login = self._whoami()
        candidates = []
        env_owner = os.getenv("GITHUB_REPO_OWNER", "")
        if env_owner:
            candidates.append(env_owner)
        if login:
            candidates.append(login)
        candidates += ["flow-bulut", "flow-bulut-test"]
        last_error = ""
        for owner in dict.fromkeys(candidates):
            code, body = self._api("GET", f"https://api.github.com/repos/{owner}/{self.repo_name}")
            last_error = body[:200]
            if code == 200:
                try:
                    info = json.loads(body)
                    branch = info.get("default_branch") or "main"
                    self._resolved = (info["owner"]["login"], branch)
                    self.repo_owner = info["owner"]["login"]
                    self.repo_branch = branch
                    return self._resolved
                except Exception:
                    pass
        # search by name
        code, body = self._api("GET", f"https://api.github.com/search/repositories?q={self.repo_name}")
        if code == 200:
            try:
                data = json.loads(body)
                for item in data.get("items", [])[:5]:
                    full = item["full_name"]
                    owner = full.split("/")[0]
                    branch = item.get("default_branch") or "main"
                    self._resolved = (owner, branch)
                    self.repo_owner = owner
                    self.repo_branch = branch
                    return self._resolved
            except Exception:
                pass
        # create under authenticated user
        if login:
            create_code, create_body = self._api(
                "POST",
                "https://api.github.com/user/repos",
                json={"name": self.repo_name, "auto_init": True, "private": False},
            )
            if create_code in (200, 201):
                try:
                    info = json.loads(create_body)
                    owner = info["owner"]["login"]
                    branch = info.get("default_branch") or "main"
                    self._resolved = (owner, branch)
                    self.repo_owner = owner
                    self.repo_branch = branch
                    return self._resolved
                except Exception:
                    pass
            last_error = create_body[:200] if create_body else last_error
        raise RuntimeError(
            f"{self.repo_name} reposu bulunamadi/olusturulamadi. "
            f"Token: {'var' if self.token else 'yok'}. Son hata: {last_error}"
        )

    def ensure_workflow_file(self, workflow_content: str) -> bool:
        owner, branch = self.resolve_repo()
        path = ".github/workflows/test.yml"
        api_path = f"/repos/{owner}/{self.repo_name}/contents/{path}?ref={branch}"
        code, body = self._api("GET", f"https://api.github.com{api_path}")
        if code == 200:
            try:
                data = json.loads(body)
                if data.get("content"):
                    content = base64.b64decode(data["content"]).decode("utf-8")
                    if content == workflow_content:
                        return True
                    sha = data["sha"]
                    new_content = base64.b64encode(workflow_content.encode("utf-8")).decode("utf-8")
                    update_url = f"https://api.github.com/repos/{owner}/{self.repo_name}/contents/{path}"
                    payload = {
                        "message": "Update test.yml",
                        "content": new_content,
                        "sha": sha,
                        "branch": branch,
                    }
                    code2, body2 = self._api("PUT", update_url, json=payload)
                    if code2 in (200, 201):
                        return True
                    raise RuntimeError(f"Update failed: {body2}")
            except RuntimeError:
                raise
            except Exception as e:
                raise RuntimeError(f"Workflow file check failed: {e}")
        # create (PUT /contents/{path})
        create_url = f"https://api.github.com/repos/{owner}/{self.repo_name}/contents/{path}"
        payload = {
            "message": "Create test.yml",
            "content": base64.b64encode(workflow_content.encode("utf-8")).decode("utf-8"),
            "branch": branch,
        }
        code, body = self._api("PUT", create_url, json=payload)
        if code in (200, 201):
            return True
        raise RuntimeError(f"Failed to create workflow file: {body}")

    def _latest_run(self, owner, workflow_file):
        runs_url = (
            f"https://api.github.com/repos/{owner}/{self.repo_name}"
            f"/actions/workflows/{workflow_file}/runs?per_page=1&event=workflow_dispatch"
        )
        code, body = self._api("GET", runs_url)
        if code != 200:
            return None
        try:
            runs = json.loads(body).get("workflow_runs", [])
            return runs[0] if runs else None
        except Exception:
            return None

    def run(self, workflow_content=None, wait=True, timeout=180) -> Dict[str, Any]:
        if workflow_content is not None:
            self.ensure_workflow_file(workflow_content)
        owner, branch = self.resolve_repo()
        workflow_file = "test.yml"

        # Dispatch oncesi en son run'i kaydet -> yeni run'i ayiklayabilmek icin
        prev = self._latest_run(owner, workflow_file)
        prev_id = prev.get("id") if prev else None

        dispatch_url = (
            f"https://api.github.com/repos/{owner}/{self.repo_name}"
            f"/actions/workflows/{workflow_file}/dispatches"
        )
        payload = {"ref": branch}
        code, body = self._api("POST", dispatch_url, json=payload)
        if code not in (200, 202):
            raise RuntimeError(f"Dispatch failed: {body}")

        if not wait:
            return {"status": "queued", "run_url": None, "run_id": None}

        start_time = time.time()
        run_id = None
        run_url = None
        while time.time() - start_time < timeout:
            run = self._latest_run(owner, workflow_file)
            if not run:
                time.sleep(2)
                continue
            if prev_id is not None and run.get("id") == prev_id:
                time.sleep(2)
                continue
            run_id = run.get("id")
            run_url = run.get("html_url")
            status = run.get("status")
            if status == "completed":
                conclusion = run.get("conclusion")
                mapping = {
                    "success": "success",
                    "failure": "failed",
                    "cancelled": "cancelled",
                    "skipped": "skipped",
                    "neutral": "neutral",
                }
                return {
                    "status": mapping.get(conclusion, conclusion or "completed"),
                    "run_url": run_url,
                    "run_id": run_id,
                }
            time.sleep(2)
        return {"status": "timeout", "run_url": run_url, "run_id": run_id}
