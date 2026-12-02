"""GitHub の公開データから統計カード（stats.svg）と言語カード（langs.svg）を作る。
外部のカード生成サービスに頼らず、GitHub Actions の中で GitHub API だけを使って描く。
ランクの計算式は github-readme-stats（MIT）と同じ考え方を使っている。
見る人の GitHub がダーク/ライトのどちらでも見えるよう、SVG 内の CSS で色を切り替える。"""
import json, math, os, sys, urllib.request
from html import escape

HERE = os.path.dirname(os.path.abspath(__file__))
USER = json.load(open(os.path.join(HERE, "config.json")))["username"]
FONT = '-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif'

QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    name
    followers { totalCount }
    pullRequests { totalCount }
    openIssues: issues(states: OPEN) { totalCount }
    closedIssues: issues(states: CLOSED) { totalCount }
    repositoriesContributedTo(contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]) { totalCount }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      totalPullRequestReviewContributions
    }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, isFork: false) {
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}"""


def gql(variables):
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("GH_TOKEN がありません")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-stats"},
    )
    res = json.load(urllib.request.urlopen(req, timeout=30))
    if res.get("errors"):
        sys.exit(f"GitHub API エラー: {res['errors']}")
    return res["data"]["user"]


def fetch():
    user, repos, after = None, [], None
    while True:
        u = gql({"login": USER, "after": after})
        user = user or u
        repos += u["repositories"]["nodes"]
        page = u["repositories"]["pageInfo"]
        if not page["hasNextPage"]:
            break
        after = page["endCursor"]
    c = user["contributionsCollection"]
    langs = {}
    for r in repos:
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            size, color = langs.get(n, (0, None))
            langs[n] = (size + e["size"], e["node"]["color"] or "#8b949e")
    return {
        "name": user["name"] or USER,
        "stars": sum(r["stargazerCount"] for r in repos),
        "commits": c["totalCommitContributions"] + c["restrictedContributionsCount"],
        "prs": user["pullRequests"]["totalCount"],
        "issues": user["openIssues"]["totalCount"] + user["closedIssues"]["totalCount"],
        "reviews": c["totalPullRequestReviewContributions"],
        "contributed": user["repositoriesContributedTo"]["totalCount"],
        "followers": user["followers"]["totalCount"],
        "langs": sorted(langs.items(), key=lambda kv: -kv[1][0]),
    }


def rank(s):
    """github-readme-stats と同じ重み・中央値で、上位何 % かとランク名を出す。"""
    exp = lambda x: 1 - 2 ** -x
    logn = lambda x: x / (1 + x)
    parts = [  # (重み, 値)
        (2, exp(s["commits"] / 250)), (3, exp(s["prs"] / 50)), (1, exp(s["issues"] / 25)),
        (1, exp(s["reviews"] / 2)), (4, logn(s["stars"] / 50)), (1, logn(s["followers"] / 10)),
    ]
    pct = (1 - sum(w * v for w, v in parts) / sum(w for w, _ in parts)) * 100
    for t, lv in zip([1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100],
                     ["S", "A+", "A", "A-", "B+", "B", "B-", "C+", "C"]):
        if pct <= t:
            return lv, pct
    return "C", pct


STYLE = f"""<style>
.title{{fill:#111111;font:600 17px {FONT}}}
.label{{fill:#57606a;font:400 13px {FONT}}}
.value{{fill:#111111;font:600 13px {FONT}}}
.small{{fill:#57606a;font:400 11px {FONT}}}
.rank{{fill:#111111;font:700 24px {FONT}}}
.track{{stroke:#111111;opacity:.1}} .ring{{stroke:#111111}} .rule{{stroke:#111111;opacity:.12}}
@media (prefers-color-scheme: dark){{
  .title,.value,.rank{{fill:#ffffff}} .label,.small{{fill:#8b949e}}
  .track,.ring,.rule{{stroke:#ffffff}}
}}
</style>"""


def svg(w, h, label, body):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(label)}">
<title>{escape(label)}</title>
{STYLE}
{body}
</svg>
'''


def stats_card(s):
    lv, pct = rank(s)
    rows = [("Total stars earned", s["stars"]), ("Commits (last year)", s["commits"]),
            ("Pull requests", s["prs"]), ("Issues", s["issues"]),
            ("Contributed to (last year)", s["contributed"])]
    body = [f'<text class="title" x="24" y="38">{escape(s["name"])}’s GitHub Stats</text>']
    for i, (k, v) in enumerate(rows):
        y = 76 + i * 25
        body.append(f'<text class="label" x="24" y="{y}">{k}</text>'
                     f'<text class="value" x="270" y="{y}" text-anchor="end">{v:,}</text>')
        if i < len(rows) - 1:
            body.append(f'<line class="rule" x1="24" y1="{y + 9}" x2="270" y2="{y + 9}" stroke-width="1"/>')
    # ランクの輪（塗りは次のランクまでの進み具合）
    cx, cy, r = 370, 110, 44
    circ = 2 * math.pi * r
    bounds = [0, 1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100]
    hi = next(b for b in bounds[1:] if pct <= b)
    lo = bounds[bounds.index(hi) - 1]
    prog = (hi - pct) / (hi - lo) if hi > lo else 1
    body.append(f'<circle class="track" cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke-width="6"/>'
                f'<circle class="ring" cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke-width="6" stroke-linecap="round"'
                f' stroke-dasharray="{circ * prog:.1f} {circ:.1f}" transform="rotate(-90 {cx} {cy})"/>'
                f'<text class="rank" x="{cx}" y="{cy + 9}" text-anchor="middle">{lv}</text>'
                f'<text class="small" x="{cx}" y="{cy + r + 24}" text-anchor="middle">Top {pct:.0f}%</text>')
    return svg(450, 200, f"GitHub stats: rank {lv}", "\n".join(body))


def langs_card(s, top=6):
    langs = s["langs"][:top]
    total = sum(v[0] for _, v in langs) or 1
    body = ['<text class="title" x="24" y="38">Most Used Languages</text>',
            '<clipPath id="bar"><rect x="24" y="56" width="262" height="8" rx="4"/></clipPath><g clip-path="url(#bar)">']
    x = 24.0
    for name, (size, color) in langs:
        wd = 262 * size / total
        body.append(f'<rect x="{x:.2f}" y="56" width="{wd + .5:.2f}" height="8" fill="{color}"/>')
        x += wd
    body.append("</g>")
    for i, (name, (size, color)) in enumerate(langs):
        col, row = i % 2, i // 2
        lx, ly = 24 + col * 136, 96 + row * 28
        body.append(f'<circle cx="{lx + 5}" cy="{ly - 4}" r="5" fill="{color}"/>'
                    f'<text class="label" x="{lx + 16}" y="{ly}">{escape(name)} '
                    f'<tspan class="small">{size / total * 100:.1f}%</tspan></text>')
    return svg(310, 200, "Most used languages", "\n".join(body))


def write(name, text):
    path = os.path.join(HERE, name)
    old = open(path).read() if os.path.exists(path) else ""
    if text != old:
        open(path, "w").write(text)
    print(f"{'updated' if text != old else 'unchanged'}: {name}")


if __name__ == "__main__":
    s = fetch()
    print({k: v for k, v in s.items() if k != "langs"}, "rank:", rank(s))
    write("stats.svg", stats_card(s))
    write("langs.svg", langs_card(s))
