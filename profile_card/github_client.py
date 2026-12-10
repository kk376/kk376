"""GitHub GraphQL v4 stats fetcher with SHA-256 incremental LOC caching."""

from __future__ import annotations

import datetime
import hashlib
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from profile_card.config import GitHubStats

GraphQLTransport = Callable[[str, dict, dict], tuple[int, dict]]

_GITHUB_GRAPHQL_URL = "https://api.github.com/graphql"

_USER_META_QUERY = """
query($login: String!) {
  user(login: $login) {
    id
    createdAt
    followers {
      totalCount
    }
    repositoriesContributedTo(contributionTypes: [COMMIT, PULL_REQUEST, REPOSITORY]) {
      totalCount
    }
  }
}
"""

_OWNED_REPOS_QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    repositories(first: 100, after: $cursor, ownerAffiliations: [OWNER], isFork: false) {
      totalCount
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        nameWithOwner
        stargazerCount
        defaultBranchRef {
          target {
            ... on Commit {
              history {
                totalCount
              }
            }
          }
        }
      }
    }
  }
}
"""

_ACCESSIBLE_REPOS_QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    repositories(
      first: 60,
      after: $cursor,
      ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]
    ) {
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        nameWithOwner
        defaultBranchRef {
          target {
            ... on Commit {
              history {
                totalCount
              }
            }
          }
        }
      }
    }
  }
}
"""

_REPO_LOC_QUERY = """
query($owner: String!, $repo: String!, $authorId: ID!, $cursor: String) {
  repository(owner: $owner, name: $repo) {
    defaultBranchRef {
      target {
        ... on Commit {
          history(first: 100, author: {id: $authorId}, after: $cursor) {
            pageInfo {
              hasNextPage
              endCursor
            }
            nodes {
              additions
              deletions
            }
          }
        }
      }
    }
  }
}
"""

_YEAR_CONTRIBS_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
      }
    }
  }
}
"""

_UPSTREAM_PRS_QUERY = """
query($searchQuery: String!, $cursor: String) {
  search(query: $searchQuery, type: ISSUE, first: 100, after: $cursor) {
    pageInfo {
      hasNextPage
      endCursor
    }
    nodes {
      ... on PullRequest {
        repository {
          nameWithOwner
        }
      }
    }
  }
}
"""

IGNORED_UPSTREAM_REPOS = frozenset({"beucismis/awesome-fetch", "nikgapps/config"})


class GitHubApiError(RuntimeError):
    """Sanitized GitHub API failure (never retains auth tokens)."""


def _sanitize_error_text(text: str, token: str) -> str:
    return text.replace(token, "[REDACTED]") if token else text


def default_graphql_transport(query: str, variables: dict, headers: dict) -> tuple[int, dict]:
    """Send a single GraphQL request using Python stdlib urllib with timeout and retries."""
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req_headers = {
        "Content-Type": "application/json",
        "Accept": "application/vnd.github+json",
        "User-Agent": "kk376-profile-card-sync/1.0",
        **headers,
    }
    for attempt in range(3):
        req = urllib.request.Request(
            _GITHUB_GRAPHQL_URL,
            data=payload,
            headers=req_headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw_body = exc.read().decode("utf-8", errors="replace")
            if exc.code in (502, 503, 504) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            try:
                parsed = json.loads(raw_body)
            except json.JSONDecodeError:
                parsed = {"message": raw_body}
            return exc.code, parsed
        except urllib.error.URLError as exc:
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise GitHubApiError(f"Network error contacting GitHub GraphQL: {exc.reason}") from exc
    raise GitHubApiError("Exhausted retries contacting GitHub GraphQL")


def _repo_hash(name_with_owner: str) -> str:
    return hashlib.sha256(name_with_owner.encode("utf-8")).hexdigest()


class GitHubStatsClient:
    """Fetches GitHub profile metrics with persistent incremental LOC caching."""

    def __init__(
        self,
        username: str,
        token: str,
        cache_path: Path,
        transport: GraphQLTransport | None = None,
        today: datetime.date | None = None,
    ) -> None:
        if not token:
            raise ValueError("A GitHub token is required to query GraphQL stats")
        self.username = username
        self._token = token
        self.cache_path = cache_path
        self._transport = transport or default_graphql_transport
        self._today = today or datetime.date.today()

    def _query(self, query: str, variables: dict) -> dict:
        headers = {"Authorization": f"bearer {self._token}"}
        status, body = self._transport(query, variables, headers)
        if status != 200:
            msg = _sanitize_error_text(str(body.get("message", body)), self._token)
            raise GitHubApiError(f"GitHub GraphQL HTTP {status}: {msg}")
        if body.get("errors"):
            msg = _sanitize_error_text(str(body["errors"]), self._token)
            raise GitHubApiError(f"GitHub GraphQL returned errors: {msg}")
        return body["data"]

    def _load_cache(self) -> dict:
        if not self.cache_path.exists():
            return {"years": {}, "repos": {}}
        data = json.loads(self.cache_path.read_text(encoding="utf-8"))
        return {
            "years": dict(data.get("years", {})),
            "repos": dict(data.get("repos", {})),
        }

    def _save_cache(self, cache: dict) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(cache, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def _fetch_owned_repos(self) -> tuple[int, int]:
        total_count = 0
        total_stars = 0
        cursor: str | None = None
        while True:
            data = self._query(_OWNED_REPOS_QUERY, {"login": self.username, "cursor": cursor})
            repos = data["user"]["repositories"]
            total_count = int(repos["totalCount"])
            for node in repos["nodes"]:
                total_stars += int(node["stargazerCount"])
            page_info = repos["pageInfo"]
            if not page_info["hasNextPage"]:
                break
            cursor = page_info["endCursor"]
        return total_count, total_stars

    def _fetch_accessible_repos(self) -> list[tuple[str, int]]:
        collected: list[tuple[str, int]] = []
        cursor: str | None = None
        while True:
            data = self._query(_ACCESSIBLE_REPOS_QUERY, {"login": self.username, "cursor": cursor})
            repos = data["user"]["repositories"]
            for node in repos["nodes"]:
                branch = node.get("defaultBranchRef")
                total_commits = int(branch["target"]["history"]["totalCount"]) if branch else 0
                collected.append((node["nameWithOwner"], total_commits))
            page_info = repos["pageInfo"]
            if not page_info["hasNextPage"]:
                break
            cursor = page_info["endCursor"]
        return collected

    def _fetch_repo_authored_loc(self, owner: str, repo: str, author_id: str) -> tuple[int, int]:
        additions = 0
        deletions = 0
        cursor: str | None = None
        while True:
            data = self._query(
                _REPO_LOC_QUERY,
                {"owner": owner, "repo": repo, "authorId": author_id, "cursor": cursor},
            )
            branch = data["repository"].get("defaultBranchRef")
            if not branch:
                break
            history = branch["target"]["history"]
            for commit in history["nodes"]:
                additions += int(commit["additions"])
                deletions += int(commit["deletions"])
            page_info = history["pageInfo"]
            if not page_info["hasNextPage"]:
                break
            cursor = page_info["endCursor"]
        return additions, deletions

    def _fetch_total_commits(self, created_year: int, cache: dict) -> int:
        years_cache: dict[str, int] = cache["years"]
        total = 0
        for year in range(created_year, self._today.year + 1):
            key = str(year)
            if year < self._today.year and key in years_cache:
                total += int(years_cache[key])
                continue
            data = self._query(
                _YEAR_CONTRIBS_QUERY,
                {
                    "login": self.username,
                    "from": f"{year}-01-01T00:00:00Z",
                    "to": f"{year}-12-31T23:59:59Z",
                },
            )
            count = int(data["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"])
            if year < self._today.year:
                years_cache[key] = count
            total += count
        return total

    def _fetch_upstream_prs(self) -> tuple[int, int]:
        search_query = f"is:pr author:{self.username} is:merged -user:{self.username}"
        pr_count = 0
        repos: set[str] = set()
        cursor: str | None = None
        while True:
            data = self._query(_UPSTREAM_PRS_QUERY, {"searchQuery": search_query, "cursor": cursor})
            search = data["search"]
            for node in search["nodes"]:
                repo_obj = (node or {}).get("repository")
                if not repo_obj:
                    continue
                name = repo_obj["nameWithOwner"]
                if name in IGNORED_UPSTREAM_REPOS:
                    continue
                pr_count += 1
                repos.add(name)
            page_info = search["pageInfo"]
            if not page_info["hasNextPage"]:
                break
            cursor = page_info["endCursor"]
        return pr_count, len(repos)

    def fetch_stats(self) -> GitHubStats:
        """Query GitHub GraphQL API and persist updated stats cache."""
        cache = self._load_cache()
        meta = self._query(_USER_META_QUERY, {"login": self.username})["user"]
        author_id = meta["id"]
        created_year = int(meta["createdAt"][:4])
        followers = int(meta["followers"]["totalCount"])
        contributed_repos = int(meta["repositoriesContributedTo"]["totalCount"])

        owned_repos, stars = self._fetch_owned_repos()
        accessible = self._fetch_accessible_repos()

        new_repos_cache: dict[str, dict[str, int]] = {}
        loc_added = 0
        loc_deleted = 0
        try:
            for name_with_owner, commit_count in accessible:
                key = _repo_hash(name_with_owner)
                cached_entry = cache["repos"].get(key)
                if commit_count == 0:
                    entry = {"commits": 0, "additions": 0, "deletions": 0}
                elif cached_entry and int(cached_entry.get("commits", -1)) == commit_count:
                    entry = {
                        "commits": commit_count,
                        "additions": int(cached_entry["additions"]),
                        "deletions": int(cached_entry["deletions"]),
                    }
                else:
                    owner, repo = name_with_owner.split("/", 1)
                    adds, dels = self._fetch_repo_authored_loc(owner, repo, author_id)
                    entry = {"commits": commit_count, "additions": adds, "deletions": dels}
                new_repos_cache[key] = entry
                loc_added += entry["additions"]
                loc_deleted += entry["deletions"]
        finally:
            if new_repos_cache:
                cache["repos"].update(new_repos_cache)
                self._save_cache(cache)

        cache["repos"] = new_repos_cache
        commits = self._fetch_total_commits(created_year, cache)
        self._save_cache(cache)
        upstream_prs, upstream_repos = self._fetch_upstream_prs()

        return GitHubStats(
            owned_repos=owned_repos,
            contributed_repos=contributed_repos,
            stars=stars,
            commits=commits,
            followers=followers,
            loc_added=loc_added,
            loc_deleted=loc_deleted,
            upstream_prs=upstream_prs,
            upstream_repos=upstream_repos,
        )
