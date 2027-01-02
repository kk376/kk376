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

from profile_card.config import (
    DEFAULT_PROFILE,
    GitHubStats,
    LanguageStat,
    PinnedRepo,
    compute_streak_stats,
)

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
    pullRequests {
      totalCount
    }
    issues {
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
        name
        nameWithOwner
        isPrivate
        description
        stargazerCount
        forkCount
        primaryLanguage {
          name
          color
        }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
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
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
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
        state
        repository {
          nameWithOwner
        }
      }
    }
  }
}
"""

IGNORED_UPSTREAM_REPOS = frozenset(
    {"beucismis/awesome-fetch", "nikgapps/config", "ratatui/awesome-ratatui"}
)
_ARTCRAFT_EXTRA_REPOS = frozenset({"UCSLabs/mailcraft", "tangency-labs/solidcraft"})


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
        pinned_names: tuple[str, ...] = DEFAULT_PROFILE.projects,
    ) -> None:
        if not token:
            raise ValueError("A GitHub token is required to query GraphQL stats")
        self.username = username
        self._token = token
        self.cache_path = cache_path
        self._transport = transport or default_graphql_transport
        self._today = today or datetime.datetime.now(datetime.timezone.utc).date()
        self._pinned_names = pinned_names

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

    def _fetch_owned_repos(
        self,
    ) -> tuple[int, int, tuple[LanguageStat, ...], tuple[PinnedRepo, ...]]:
        total_count = 0
        total_stars = 0
        lang_totals: dict[str, list[object]] = {}
        pins_by_name: dict[str, PinnedRepo] = {}
        pinned_set = set(self._pinned_names)
        cursor: str | None = None
        while True:
            data = self._query(_OWNED_REPOS_QUERY, {"login": self.username, "cursor": cursor})
            repos = data["user"]["repositories"]
            total_count = int(repos["totalCount"])
            for node in repos["nodes"]:
                stars = int(node["stargazerCount"])
                total_stars += stars
                if node.get("isPrivate", False):
                    continue

                for edge in (node.get("languages") or {}).get("edges", []):
                    size = int(edge.get("size", 0))
                    lang_node = edge.get("node") or {}
                    lang_name = lang_node.get("name")
                    if size > 0 and lang_name:
                        color = lang_node.get("color") or "#89b4fa"
                        if lang_name in lang_totals:
                            lang_totals[lang_name][0] = int(lang_totals[lang_name][0]) + size
                        else:
                            lang_totals[lang_name] = [size, color]

                repo_name = node.get("name") or node.get("nameWithOwner", "").split("/", 1)[-1]
                if repo_name in pinned_set:
                    primary = node.get("primaryLanguage") or {}
                    pins_by_name[repo_name] = PinnedRepo(
                        owner=self.username,
                        name=repo_name,
                        description=str(node.get("description") or ""),
                        stars=stars,
                        forks=int(node.get("forkCount", 0)),
                        language=primary.get("name"),
                        language_color=primary.get("color"),
                    )
            page_info = repos["pageInfo"]
            if not page_info["hasNextPage"]:
                break
            cursor = page_info["endCursor"]

        languages = tuple(
            LanguageStat(name=name, color=str(pair[1]), size=int(pair[0]))
            for name, pair in sorted(lang_totals.items(), key=lambda item: (-int(item[1][0]), item[0]))
        )
        pinned = tuple(pins_by_name[name] for name in self._pinned_names if name in pins_by_name)
        return total_count, total_stars, languages, pinned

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

    def _fetch_yearly_contributions(
        self,
        created_year: int,
        cache: dict,
    ) -> tuple[int, set[datetime.date]]:
        years_cache: dict[str, object] = cache["years"]
        total = 0
        active_dates: set[datetime.date] = set()
        for year in range(created_year, self._today.year + 1):
            key = str(year)
            cached = years_cache.get(key)
            # Keep prior year mutable during the first week of January so late Dec 31 commits still land.
            year_settled = (self._today - datetime.date(year, 12, 31)).days > 7
            if year_settled and isinstance(cached, dict) and "active_dates" in cached:
                total += int(cached["total"])
                for raw_date in cached["active_dates"]:
                    active_dates.add(datetime.date.fromisoformat(str(raw_date)))
                continue

            data = self._query(
                _YEAR_CONTRIBS_QUERY,
                {
                    "login": self.username,
                    "from": f"{year}-01-01T00:00:00Z",
                    "to": f"{year}-12-31T23:59:59Z",
                },
            )
            cal = data["user"]["contributionsCollection"]["contributionCalendar"]
            count = int(cal["totalContributions"])
            year_dates: list[str] = []
            for week in cal.get("weeks", []):
                for day in week.get("contributionDays", []):
                    if int(day.get("contributionCount", 0)) > 0:
                        date_str = str(day["date"])
                        year_dates.append(date_str)
                        active_dates.add(datetime.date.fromisoformat(date_str))
            if year < self._today.year:
                years_cache[key] = {"total": count, "active_dates": sorted(year_dates)}
            total += count
        return total, active_dates

    def _fetch_upstream_prs(self) -> tuple[int, int, int, int, int, int, int, int]:
        search_query = f"is:pr author:{self.username} -user:{self.username}"
        total_external_prs = 0
        upstream_pr_count = 0
        upstream_repos: set[str] = set()
        merged_pr_count = 0
        merged_repos: set[str] = set()
        dashcraft_prs = 0
        artcraft_prs = 0
        artcraft_repos: set[str] = set()
        cursor: str | None = None
        while True:
            data = self._query(_UPSTREAM_PRS_QUERY, {"searchQuery": search_query, "cursor": cursor})
            search = data["search"]
            for node in search["nodes"]:
                repo_obj = (node or {}).get("repository")
                if not repo_obj:
                    continue
                total_external_prs += 1
                if str(node.get("state", "MERGED")).upper() != "MERGED":
                    continue
                name = repo_obj["nameWithOwner"]
                merged_pr_count += 1
                merged_repos.add(name)
                if name in IGNORED_UPSTREAM_REPOS:
                    continue
                upstream_pr_count += 1
                upstream_repos.add(name)
                if name == "Jxck-S/dashcraft":
                    dashcraft_prs += 1
                elif name.startswith("storytold/") or name in _ARTCRAFT_EXTRA_REPOS:
                    artcraft_prs += 1
                    artcraft_repos.add(name)
            page_info = search["pageInfo"]
            if not page_info["hasNextPage"]:
                break
            cursor = page_info["endCursor"]
        return (
            total_external_prs,
            upstream_pr_count,
            len(upstream_repos),
            merged_pr_count,
            len(merged_repos),
            dashcraft_prs,
            artcraft_prs,
            len(artcraft_repos),
        )

    def fetch_stats(self) -> GitHubStats:
        """Query GitHub GraphQL API and persist updated stats cache."""
        cache = self._load_cache()
        meta = self._query(_USER_META_QUERY, {"login": self.username})["user"]
        author_id = meta["id"]
        created_at = datetime.date.fromisoformat(meta["createdAt"][:10])
        created_year = created_at.year
        followers = int(meta["followers"]["totalCount"])
        total_issues = int((meta.get("issues") or {}).get("totalCount", 0))
        contributed_repos = int(meta["repositoriesContributedTo"]["totalCount"])

        owned_repos, stars, languages, pinned_repos = self._fetch_owned_repos()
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
        commits, active_dates = self._fetch_yearly_contributions(created_year, cache)
        self._save_cache(cache)
        (
            total_external_prs,
            upstream_prs,
            upstream_repos,
            external_merged_prs,
            external_merged_repos,
            dashcraft_prs,
            artcraft_prs,
            artcraft_repos,
        ) = self._fetch_upstream_prs()
        streak = compute_streak_stats(active_dates, commits, created_at, self._today)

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
            external_merged_prs=external_merged_prs,
            external_merged_repos=external_merged_repos,
            dashcraft_prs=dashcraft_prs,
            artcraft_prs=artcraft_prs,
            artcraft_repos=artcraft_repos,
            total_prs=total_external_prs,
            total_issues=total_issues,
            languages=languages,
            streak=streak,
            pinned_repos=pinned_repos,
        )
