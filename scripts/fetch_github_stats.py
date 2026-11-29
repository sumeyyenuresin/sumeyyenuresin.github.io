"""Collects public GitHub statistics for the portfolio site and writes data/github-stats.json.

Runs daily in .github/workflows/update-stats.yml. Uses only the standard library.

    GITHUB_TOKEN=... python scripts/fetch_github_stats.py sumeyyenuresin
"""

import json
import os
import sys
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

API = "https://api.github.com"


def get(path, **params):
    url = f"{API}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
        return json.load(r)


def own_repos(user):
    repos, page = [], 1
    while True:
        batch = get(f"/users/{user}/repos", per_page=100, page=page, type="owner")
        repos += batch
        if len(batch) < 100:
            return repos
        page += 1


def main(user):
    profile = get(f"/users/{user}")
    repos = [r for r in own_repos(user) if not r["fork"] and not r["archived"]]

    languages = Counter()
    for repo in repos:
        if repo["name"].lower() == f"{user}.github.io".lower():
            continue  # the site itself would count as HTML/CSS
        languages.update(get(f"/repos/{user}/{repo['name']}/languages"))

    merged = get(
        "/search/issues", q=f"author:{user} is:pr is:merged -user:{user}", per_page=100,
        sort="created", order="desc",
    )
    open_prs = get("/search/issues", q=f"author:{user} is:pr is:open -user:{user}", per_page=100)

    def pr(item):
        return {
            "repo": item["repository_url"].removeprefix(f"{API}/repos/"),
            "number": item["number"],
            "title": item["title"],
            "url": item["html_url"],
            "date": (item.get("closed_at") or item["created_at"])[:10],
        }

    total_bytes = sum(languages.values()) or 1
    stats = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "user": user,
        "public_repos": profile["public_repos"],
        "followers": profile["followers"],
        "stars": sum(r["stargazers_count"] for r in repos),
        "languages": [
            {"name": name, "share": round(n / total_bytes, 4)}
            for name, n in languages.most_common()
        ],
        "merged_external_prs": [pr(i) for i in merged["items"]],
        "open_external_prs": [pr(i) for i in open_prs["items"]],
        "recently_updated": [
            {"name": r["name"], "url": r["html_url"], "pushed_at": r["pushed_at"][:10]}
            for r in sorted(repos, key=lambda r: r["pushed_at"], reverse=True)[:5]
        ],
    }

    out = Path(__file__).resolve().parent.parent / "data" / "github-stats.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {out}: {len(repos)} repos, {stats['stars']} stars, "
          f"{len(stats['merged_external_prs'])} merged external PRs")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "sumeyyenuresin")
