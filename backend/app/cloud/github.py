import asyncio
import base64
from dataclasses import dataclass

import httpx
from nacl import encoding, public


class GitHubError(Exception):
    pass


class GitHubNotConfiguredError(GitHubError):
    pass


class GitHubAuthError(GitHubError):
    pass


class RepoAlreadyExistsError(GitHubError):
    pass


@dataclass(frozen=True)
class Repo:
    name: str
    html_url: str
    default_branch: str


class GitHub:
    """Thin async client for the parts of the GitHub API we use. Repos live under ``owner``."""

    API = "https://api.github.com"

    def __init__(self, *, token: str | None, owner: str | None, client: httpx.AsyncClient | None = None):
        if not token or not owner:
            raise GitHubNotConfiguredError("GITHUB__TOKEN and GITHUB__OWNER must be configured")
        self.owner = owner
        self._client = client or httpx.AsyncClient(
            base_url=self.API,
            timeout=30,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )

    async def create_repo(self, name: str, description: str) -> Repo:
        """Create a private repo with an initial commit, under the owner (org or user)."""
        owner_type = (await self._request("GET", f"/users/{self.owner}")).json()["type"]
        path = f"/orgs/{self.owner}/repos" if owner_type == "Organization" else "/user/repos"
        resp = await self._request(
            "POST",
            path,
            json={"name": name, "description": description, "private": True, "auto_init": True},
            ok_statuses=(201, 422),
        )
        if resp.status_code == 422:
            raise RepoAlreadyExistsError(f"Repository {name} already exists")
        return self._repo(resp.json())

    async def get_repo(self, name: str) -> Repo:
        return self._repo((await self._request("GET", f"/repos/{self.owner}/{name}")).json())

    async def push_files(self, repo: Repo, files: dict[str, str], message: str) -> None:
        """Commit ``files`` (path -> text) on top of the default branch as a single commit."""
        base = f"/repos/{self.owner}/{repo.name}/git"
        ref_path = f"{base}/ref/heads/{repo.default_branch}"
        head_sha = await self._get_head_with_retry(ref_path)
        base_tree = (await self._request("GET", f"{base}/commits/{head_sha}")).json()["tree"]["sha"]
        tree = (
            await self._request(
                "POST",
                f"{base}/trees",
                json={
                    "base_tree": base_tree,
                    "tree": [
                        {"path": p, "mode": "100644", "type": "blob", "content": c}
                        for p, c in sorted(files.items())
                    ],
                },
            )
        ).json()["sha"]
        commit = (
            await self._request(
                "POST", f"{base}/commits", json={"message": message, "tree": tree, "parents": [head_sha]}
            )
        ).json()["sha"]
        await self._request(
            "PATCH", f"{base}/refs/heads/{repo.default_branch}", json={"sha": commit}
        )

    async def set_secret(self, repo: Repo, name: str, value: str) -> None:
        base = f"/repos/{self.owner}/{repo.name}/actions"
        key = (await self._request("GET", f"{base}/secrets/public-key")).json()
        sealed = public.SealedBox(public.PublicKey(key["key"].encode(), encoding.Base64Encoder()))
        encrypted = base64.b64encode(sealed.encrypt(value.encode())).decode()
        await self._request(
            "PUT",
            f"{base}/secrets/{name}",
            json={"encrypted_value": encrypted, "key_id": key["key_id"]},
            ok_statuses=(201, 204),
        )

    async def set_variable(self, repo: Repo, name: str, value: str) -> None:
        base = f"/repos/{self.owner}/{repo.name}/actions/variables"
        resp = await self._request(
            "POST", base, json={"name": name, "value": value}, ok_statuses=(201, 409, 422)
        )
        if resp.status_code != 201:  # already exists: update it
            await self._request("PATCH", f"{base}/{name}", json={"name": name, "value": value}, ok_statuses=(204,))

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _get_head_with_retry(self, ref_path: str) -> str:
        # auto_init commits can take a moment to become visible to the Git Data API.
        for attempt in range(5):
            resp = await self._request("GET", ref_path, ok_statuses=(200, 404, 409))
            if resp.status_code == 200:
                return resp.json()["object"]["sha"]
            await asyncio.sleep(0.5 * (attempt + 1))
        raise GitHubError("Repository default branch is not ready")

    async def _request(
        self, method: str, path: str, *, ok_statuses: tuple[int, ...] = (200, 201, 204), **kwargs
    ) -> httpx.Response:
        try:
            resp = await self._client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise GitHubError(f"Could not reach GitHub: {exc}") from exc
        if resp.status_code in ok_statuses:
            return resp
        if resp.status_code in (401, 403):
            raise GitHubAuthError("GitHub rejected the platform token (check scopes)")
        raise GitHubError(f"GitHub {method} {path} failed: {resp.status_code} {resp.text[:200]}")

    @staticmethod
    def _repo(data: dict) -> Repo:
        return Repo(name=data["name"], html_url=data["html_url"], default_branch=data["default_branch"])
