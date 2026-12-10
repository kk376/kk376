import datetime
import json
import tempfile
import unittest
from pathlib import Path

from profile_card.github_client import GitHubApiError, GitHubStatsClient


class FakeTransport:
    def __init__(self, responses: list[tuple[int, dict]]) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, query: str, variables: dict, headers: dict) -> tuple[int, dict]:
        self.calls.append((query, variables))
        if not self.responses:
            raise AssertionError(f"Unexpected GraphQL call with variables={variables}")
        return self.responses.pop(0)


class TestGitHubClient(unittest.TestCase):
    def test_collect_stats_uses_cache_and_author_filtered_loc(self) -> None:
        transport = FakeTransport([
            # 1. User metadata
            (200, {
                "data": {
                    "user": {
                        "id": "USER_1",
                        "createdAt": "2025-01-01T00:00:00Z",
                        "followers": {"totalCount": 5},
                        "repositoriesContributedTo": {"totalCount": 20},
                    }
                }
            }),
            # 2. Owned non-fork repos page
            (200, {
                "data": {
                    "user": {
                        "repositories": {
                            "totalCount": 2,
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "nodes": [
                                {
                                    "nameWithOwner": "kk376/kkfetch",
                                    "stargazerCount": 5,
                                    "defaultBranchRef": {"target": {"history": {"totalCount": 10}}},
                                },
                                {
                                    "nameWithOwner": "kk376/empty-repo",
                                    "stargazerCount": 1,
                                    "defaultBranchRef": None,
                                },
                            ],
                        }
                    }
                }
            }),
            # 3. Accessible repos (owned + collaborator + org) for LOC
            (200, {
                "data": {
                    "user": {
                        "repositories": {
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "nodes": [
                                {
                                    "nameWithOwner": "kk376/kkfetch",
                                    "defaultBranchRef": {"target": {"history": {"totalCount": 10}}},
                                },
                            ],
                        }
                    }
                }
            }),
            # 4. Author-filtered commit history for kk376/kkfetch
            (200, {
                "data": {
                    "repository": {
                        "defaultBranchRef": {
                            "target": {
                                "history": {
                                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                                    "nodes": [
                                        {"additions": 100, "deletions": 20},
                                        {"additions": 50, "deletions": 10},
                                    ],
                                }
                            }
                        }
                    }
                }
            }),
            # 5. Yearly contributions (2025, 2026)
            (200, {"data": {"user": {"contributionsCollection": {"contributionCalendar": {"totalContributions": 300}}}}}),
            (200, {"data": {"user": {"contributionsCollection": {"contributionCalendar": {"totalContributions": 450}}}}}),
            # 6. Upstream merged PRs search (includes excluded repos that must be filtered out)
            (200, {
                "data": {
                    "search": {
                        "pageInfo": {"hasNextPage": False, "endCursor": None},
                        "nodes": [
                            {"repository": {"nameWithOwner": "Jxck-S/dashcraft"}},
                            {"repository": {"nameWithOwner": "Jxck-S/dashcraft"}},
                            {"repository": {"nameWithOwner": "fastfetch-cli/fastfetch"}},
                            {"repository": {"nameWithOwner": "beucismis/awesome-fetch"}},
                            {"repository": {"nameWithOwner": "nikgapps/config"}},
                        ],
                    }
                }
            }),
        ])

        with tempfile.TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "stats_cache.json"
            client = GitHubStatsClient(
                username="kk376",
                token="ghp_secret_never_leak_me",
                cache_path=cache_path,
                transport=transport,
                today=datetime.date(2026, 12, 10),
            )
            stats = client.fetch_stats()

            self.assertEqual(stats.owned_repos, 2)
            self.assertEqual(stats.contributed_repos, 20)
            self.assertEqual(stats.stars, 6)
            self.assertEqual(stats.commits, 750)
            self.assertEqual(stats.followers, 5)
            self.assertEqual(stats.loc_added, 150)
            self.assertEqual(stats.loc_deleted, 30)
            self.assertEqual(stats.loc_net, 120)
            self.assertEqual(stats.upstream_prs, 3)
            self.assertEqual(stats.upstream_repos, 2)

            # Cache persisted on disk; verify repo name is hashed, not stored raw
            raw_cache = cache_path.read_text(encoding="utf-8")
            self.assertNotIn("kk376/kkfetch", raw_cache)
            parsed = json.loads(raw_cache)
            self.assertIn("repos", parsed)

            # Second run with unchanged commit totalCount skips commit history query!
            transport_cached = FakeTransport([
                (200, {
                    "data": {
                        "user": {
                            "id": "USER_1",
                            "createdAt": "2025-01-01T00:00:00Z",
                            "followers": {"totalCount": 6},
                            "repositoriesContributedTo": {"totalCount": 21},
                        }
                    }
                }),
                (200, {
                    "data": {
                        "user": {
                            "repositories": {
                                "totalCount": 2,
                                "pageInfo": {"hasNextPage": False, "endCursor": None},
                                "nodes": [
                                    {"nameWithOwner": "kk376/kkfetch", "stargazerCount": 5, "defaultBranchRef": None},
                                ],
                            }
                        }
                    }
                }),
                (200, {
                    "data": {
                        "user": {
                            "repositories": {
                                "pageInfo": {"hasNextPage": False, "endCursor": None},
                                "nodes": [
                                    {
                                        "nameWithOwner": "kk376/kkfetch",
                                        "defaultBranchRef": {"target": {"history": {"totalCount": 10}}},
                                    },
                                ],
                            }
                        }
                    }
                }),
                # Note: 2025 came from past-year cache, so only 2026 is queried!
                (200, {"data": {"user": {"contributionsCollection": {"contributionCalendar": {"totalContributions": 460}}}}}),
                (200, {
                    "data": {
                        "search": {
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "nodes": [{"repository": {"nameWithOwner": "Jxck-S/dashcraft"}}],
                        }
                    }
                }),
            ])
            client2 = GitHubStatsClient(
                username="kk376",
                token="ghp_secret_never_leak_me",
                cache_path=cache_path,
                transport=transport_cached,
                today=datetime.date(2026, 12, 10),
            )
            stats2 = client2.fetch_stats()
            self.assertEqual(stats2.loc_added, 150)
            self.assertEqual(stats2.commits, 760)
            self.assertEqual(stats2.upstream_prs, 1)
            self.assertEqual(stats2.upstream_repos, 1)
            self.assertEqual(len(transport_cached.calls), 5)

    def test_api_error_never_leaks_token(self) -> None:
        secret = "ghp_super_secret_token_999"
        transport = FakeTransport([(403, {"message": f"Bad credentials {secret}"})])
        with tempfile.TemporaryDirectory() as tmp:
            client = GitHubStatsClient(
                username="kk376",
                token=secret,
                cache_path=Path(tmp) / "cache.json",
                transport=transport,
                today=datetime.date(2026, 12, 10),
            )
            with self.assertRaises(GitHubApiError) as ctx:
                client.fetch_stats()
            self.assertNotIn(secret, str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
