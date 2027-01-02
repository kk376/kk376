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
                            {"repository": {"nameWithOwner": "ratatui/awesome-ratatui"}},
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

    def test_collects_public_languages_pins_prs_issues_and_upgrades_legacy_year_cache(self) -> None:
        transport = FakeTransport([
            (200, {
                "data": {
                    "user": {
                        "id": "USER_1",
                        "createdAt": "2025-04-17T00:00:00Z",
                        "followers": {"totalCount": 5},
                        "pullRequests": {"totalCount": 91},
                        "issues": {"totalCount": 3},
                        "repositoriesContributedTo": {"totalCount": 37},
                    }
                }
            }),
            (200, {
                "data": {
                    "user": {
                        "repositories": {
                            "totalCount": 3,
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "nodes": [
                                {
                                    "name": "kkfetch",
                                    "nameWithOwner": "kk376/kkfetch",
                                    "isPrivate": False,
                                    "description": "Fast fetch tool",
                                    "stargazerCount": 5,
                                    "forkCount": 2,
                                    "primaryLanguage": {"name": "Rust", "color": "#dea584"},
                                    "languages": {"edges": [{"size": 1000, "node": {"name": "Rust", "color": "#dea584"}}]},
                                },
                                {
                                    "name": "portfolio",
                                    "nameWithOwner": "kk376/portfolio",
                                    "isPrivate": True,
                                    "description": "Private site",
                                    "stargazerCount": 0,
                                    "forkCount": 0,
                                    "primaryLanguage": {"name": "TypeScript", "color": "#3178c6"},
                                    "languages": {"edges": [{"size": 999999, "node": {"name": "TypeScript", "color": "#3178c6"}}]},
                                },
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
                            "nodes": [],
                        }
                    }
                }
            }),
            # Legacy integer cache entry for 2025 triggers upgrade fetch for active_dates
            (200, {
                "data": {
                    "user": {
                        "contributionsCollection": {
                            "contributionCalendar": {
                                "totalContributions": 2,
                                "weeks": [{"contributionDays": [{"date": "2025-12-31", "contributionCount": 2}]}],
                            }
                        }
                    }
                }
            }),
            (200, {
                "data": {
                    "user": {
                        "contributionsCollection": {
                            "contributionCalendar": {
                                "totalContributions": 3,
                                "weeks": [{"contributionDays": [{"date": "2026-01-01", "contributionCount": 3}]}],
                            }
                        }
                    }
                }
            }),
            (200, {
                "data": {
                    "search": {
                        "pageInfo": {"hasNextPage": False, "endCursor": None},
                        "nodes": [
                            {"state": "MERGED", "repository": {"nameWithOwner": "Jxck-S/dashcraft"}},
                            {"state": "OPEN", "repository": {"nameWithOwner": "storytold/materialcraft"}},
                            {"state": "CLOSED", "repository": {"nameWithOwner": "storytold/pdfcraft"}},
                        ],
                    }
                }
            }),
        ])

        with tempfile.TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "stats_cache.json"
            # Legacy integer format for 2025
            cache_path.write_text(json.dumps({"years": {"2025": 2}, "repos": {}}), encoding="utf-8")
            client = GitHubStatsClient(
                username="kk376",
                token="ghp_test",
                cache_path=cache_path,
                transport=transport,
                today=datetime.date(2026, 1, 2),
                pinned_names=("kkfetch", "portfolio"),
            )
            stats = client.fetch_stats()

            # total_prs counts only external (-user:kk376) PRs, never user.pullRequests (91)
            self.assertEqual(stats.total_prs, 3)
            self.assertEqual(stats.upstream_prs, 1)
            self.assertEqual(stats.upstream_repos, 1)
            self.assertEqual(stats.dashcraft_prs, 1)
            self.assertEqual(stats.total_issues, 3)
            # Private repo languages & pins excluded cleanly
            self.assertEqual([lang.name for lang in stats.languages], ["Rust"])
            self.assertEqual([pin.name for pin in stats.pinned_repos], ["kkfetch"])
            self.assertEqual(stats.pinned_repos[0].forks, 2)
            # Streak spans 2025-12-31 -> 2026-01-01 across legacy year upgrade
            self.assertIsNotNone(stats.streak)
            assert stats.streak is not None
            self.assertEqual(stats.streak.current_streak, 2)
            self.assertEqual(stats.streak.current_range, "Dec 31, 2025 - Jan 1, 2026")
            persisted = json.loads(cache_path.read_text(encoding="utf-8"))
            self.assertEqual(persisted["years"]["2025"]["active_dates"], ["2025-12-31"])

    def test_refreshes_previous_year_during_january_grace_window(self) -> None:
        transport = FakeTransport([
            (200, {
                "data": {
                    "user": {
                        "id": "USER_1",
                        "createdAt": "2026-01-01T00:00:00Z",
                        "followers": {"totalCount": 5},
                        "pullRequests": {"totalCount": 92},
                        "issues": {"totalCount": 3},
                        "repositoriesContributedTo": {"totalCount": 37},
                    }
                }
            }),
            (200, {"data": {"user": {"repositories": {"totalCount": 0, "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}),
            (200, {"data": {"user": {"repositories": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}}),
            # 2026 must still be queried on 2027-01-02 so Dec 31 commits are picked up.
            (200, {
                "data": {
                    "user": {
                        "contributionsCollection": {
                            "contributionCalendar": {
                                "totalContributions": 10,
                                "weeks": [{"contributionDays": [{"date": "2026-12-31", "contributionCount": 2}]}],
                            }
                        }
                    }
                }
            }),
            (200, {
                "data": {
                    "user": {
                        "contributionsCollection": {
                            "contributionCalendar": {
                                "totalContributions": 1,
                                "weeks": [{"contributionDays": [{"date": "2027-01-01", "contributionCount": 1}]}],
                            }
                        }
                    }
                }
            }),
            (200, {"data": {"search": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}),
        ])

        with tempfile.TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "stats_cache.json"
            cache_path.write_text(
                json.dumps({"years": {"2026": {"total": 8, "active_dates": []}}, "repos": {}}),
                encoding="utf-8",
            )
            client = GitHubStatsClient(
                username="kk376",
                token="ghp_test",
                cache_path=cache_path,
                transport=transport,
                today=datetime.date(2027, 1, 2),
            )
            stats = client.fetch_stats()
            self.assertEqual(stats.commits, 11)
            self.assertIsNotNone(stats.streak)
            assert stats.streak is not None
            self.assertEqual(stats.streak.current_streak, 2)
            self.assertEqual(stats.streak.current_range, "Dec 31, 2026 - Jan 1, 2027")


if __name__ == "__main__":
    unittest.main()
