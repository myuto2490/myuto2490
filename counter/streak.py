"""GitHub の草（コントリビューションカレンダー）から連続日数カードを作る。
英語版 streak.svg と日本語版 streak-ja.svg を書き出す。
外部のカード生成サービスに頼らず、GitHub Actions の中で GitHub API だけを使って描く。"""
import datetime as dt, json, math, os, sys, urllib.request
from html import escape

HERE = os.path.dirname(os.path.abspath(__file__))
USER = json.load(open(os.path.join(HERE, "config.json")))["username"]
FONT = '-apple-system,BlinkMacSystemFont,"Segoe UI","Hiragino Sans","Noto Sans JP",Helvetica,Arial,sans-serif'

TEXT = {
    "en": dict(total="Total Contributions", current="Current Streak", longest="Longest Streak",
               present="Present", file="streak.svg"),
    "ja": dict(total="総コントリビューション", current="現在の連続日数", longest="最長の連続日数",
               present="現在", file="streak-ja.svg"),
}


def gql(query, variables):
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("GH_TOKEN がありません")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-streak"},
    )
    res = json.load(urllib.request.urlopen(req, timeout=30))
    if res.get("errors"):
        sys.exit(f"GitHub API エラー: {res['errors']}")
    return res["data"]["user"]


def fetch_days():
    """アカウント作成から今日までの {日付: 件数}。API は 1 回 1 年までなので年ごとに取る。"""
    created = gql("query($l:String!){user(login:$l){createdAt}}", {"l": USER})["createdAt"]
    q = """query($l:String!,$f:DateTime!,$t:DateTime!){user(login:$l){
      contributionsCollection(from:$f,to:$t){contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""
    days = {}
    jst = dt.timezone(dt.timedelta(hours=9))  # 草の日付の区切りを日本時間にする
    now = dt.datetime.now(jst)
    start = dt.datetime.fromisoformat(created.replace("Z", "+00:00")).astimezone(jst)
    while start < now:
        end = min(start + dt.timedelta(days=365), now)
        cal = gql(q, {"l": USER, "f": start.isoformat(), "t": end.isoformat()})
        for w in cal["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                days[dt.date.fromisoformat(d["date"])] = d["contributionCount"]
        start = end
    return days


def summarize(days, today):
    days = {d: n for d, n in days.items() if d <= today}
    active = sorted(d for d, n in days.items() if n > 0)
    total = sum(days.values())
    first = active[0] if active else today
    # 最長の連続
    best, run_start, prev = (0, None, None), None, None
    for d in active:
        run_start = d if prev is None or (d - prev).days != 1 else run_start
        length = (d - run_start).days + 1
        if length > best[0]:
            best = (length, run_start, d)
        prev = d
    # 現在の連続（今日がまだ 0 件なら、昨日までで数える）
    end = today if days.get(today, 0) > 0 else today - dt.timedelta(days=1)
    cur, d = 0, end
    while days.get(d, 0) > 0:
        cur += 1
        d -= dt.timedelta(days=1)
    cur_range = (d + dt.timedelta(days=1), end) if cur else None
    return dict(total=total, first=first, current=cur, current_range=cur_range,
                longest=best[0], longest_range=best[1:] if best[0] else None)


def fmt(d, lang, today):
    if lang == "ja":
        return f"{d.year}/{d.month}/{d.day}" if d.year != today.year else f"{d.month}/{d.day}"
    return d.strftime("%b %-d, %Y") if d.year != today.year else d.strftime("%b %-d")


def span(r, lang, today):
    if not r:
        return ""
    a, b = r
    return fmt(a, lang, today) if a == b else f"{fmt(a, lang, today)} - {fmt(b, lang, today)}"


def card(s, lang, today):
    t = TEXT[lang]
    w, h = 495, 195
    c1, c2, c3 = w / 6, w / 2, w * 5 / 6
    since = f"{fmt(s['first'], lang, today)} - {t['present']}"
    r = 40
    circ = 2 * math.pi * r
    body = f'''<line class="rule" x1="{w/3:.1f}" y1="28" x2="{w/3:.1f}" y2="170"/>
<line class="rule" x1="{w*2/3:.1f}" y1="28" x2="{w*2/3:.1f}" y2="170"/>
<text class="num" x="{c1:.1f}" y="88" text-anchor="middle">{s["total"]:,}</text>
<text class="label" x="{c1:.1f}" y="120" text-anchor="middle">{t["total"]}</text>
<text class="small" x="{c1:.1f}" y="145" text-anchor="middle">{escape(since)}</text>
<circle class="ring" cx="{c2:.1f}" cy="72" r="{r}" fill="none" stroke-width="5"
  stroke-dasharray="{circ:.1f}" transform="rotate(-90 {c2:.1f} 72)"/>
<text class="num" x="{c2:.1f}" y="83" text-anchor="middle">{s["current"]}</text>
<text class="label strong" x="{c2:.1f}" y="140" text-anchor="middle">{t["current"]}</text>
<text class="small" x="{c2:.1f}" y="163" text-anchor="middle">{escape(span(s["current_range"], lang, today))}</text>
<text class="num" x="{c3:.1f}" y="88" text-anchor="middle">{s["longest"]}</text>
<text class="label" x="{c3:.1f}" y="120" text-anchor="middle">{t["longest"]}</text>
<text class="small" x="{c3:.1f}" y="145" text-anchor="middle">{escape(span(s["longest_range"], lang, today))}</text>'''
    label = f'{t["total"]} {s["total"]}, {t["current"]} {s["current"]}, {t["longest"]} {s["longest"]}'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(label)}">
<title>{escape(label)}</title>
<style>
.num{{fill:#111111;font:700 28px {FONT}}}
.label{{fill:#111111;font:400 14px {FONT}}} .strong{{font-weight:600}}
.small{{fill:#57606a;font:400 12px {FONT}}}
.ring{{stroke:#111111}} .rule{{stroke:#111111;opacity:.15;stroke-width:1}}
@media (prefers-color-scheme: dark){{
  .num,.label{{fill:#ffffff}} .small{{fill:#8b949e}} .ring,.rule{{stroke:#ffffff}}
}}
</style>
{body}
</svg>
'''


def write(name, text):
    path = os.path.join(HERE, name)
    old = open(path).read() if os.path.exists(path) else ""
    if text != old:
        open(path, "w").write(text)
    print(f"{'updated' if text != old else 'unchanged'}: {name}")


if __name__ == "__main__":
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()  # 日本時間の今日
    s = summarize(fetch_days(), today)
    print(s)
    for lang in TEXT:
        write(TEXT[lang]["file"], card(s, lang, today))
