#!/usr/bin/env python3
"""Generate assets/activity-graph.svg: daily GitHub contributions for the last 90 days.

Uses the GraphQL API when GITHUB_TOKEN is set (as in the workflow); otherwise falls
back to parsing the public contributions page. Standard library only.
"""
import html
import json
import os
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone

USER = os.environ.get("GH_USER", "vincentmuiruri")
DAYS = 90
OUT = os.environ.get("OUT", "assets/activity-graph.svg")
ACCENT = "#a855f7"
TEXT = "#8b949e"
GRID = "#8b949e"


def fetch_graphql(token):
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=DAYS)
    query = """query($login:String!,$from:DateTime!,$to:DateTime!){
      user(login:$login){contributionsCollection(from:$from,to:$to){
        contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""
    body = json.dumps({"query": query, "variables": {
        "login": USER, "from": start.isoformat(), "to": end.isoformat()}}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", data=body, headers={
        "Authorization": f"bearer {token}", "User-Agent": "activity-graph"})
    data = json.load(urllib.request.urlopen(req, timeout=30))
    if "errors" in data:
        raise RuntimeError(data["errors"])
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return {d["date"]: d["contributionCount"] for w in weeks for d in w["contributionDays"]}


def fetch_public_page():
    req = urllib.request.Request(f"https://github.com/users/{USER}/contributions",
                                 headers={"User-Agent": "activity-graph"})
    page = urllib.request.urlopen(req, timeout=30).read().decode()
    dates = dict(re.findall(r'data-date="([\d-]+)"[^>]*?id="(contribution-day-component-[\d-]+)"', page))
    dates = {v: k for k, v in dates.items()}
    counts = {}
    for cid, text in re.findall(r'for="(contribution-day-component-[\d-]+)"[^>]*>([^<]*)<', page):
        m = re.match(r"(\d+) contribution", text)
        if cid in dates:
            counts[dates[cid]] = int(m.group(1)) if m else 0
    if not counts:
        raise RuntimeError("could not parse contributions page")
    return counts


def build_svg(series):
    w, h = 900, 260
    left, right, top, bottom = 44, 20, 54, 38
    pw, ph = w - left - right, h - top - bottom
    peak = max(max(v for _, v in series), 4)
    peak = peak + (-peak % 4)  # round up to a multiple of 4 for even gridlines
    n = len(series)
    x = lambda i: left + pw * i / (n - 1)
    y = lambda v: top + ph * (1 - v / peak)
    pts = [(x(i), y(v)) for i, (_, v) in enumerate(series)]
    line = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
    area = f"{left},{top + ph} {line} {left + pw},{top + ph}"
    total = sum(v for _, v in series)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
           f'role="img" aria-label="Daily GitHub contributions over the last {DAYS} days">',
           f'<style>text{{font:12px "Segoe UI",Ubuntu,Sans-Serif;fill:{TEXT}}}'
           f'.t{{font-size:16px;font-weight:600;fill:{ACCENT}}}</style>',
           '<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">'
           f'<stop offset="0" stop-color="{ACCENT}" stop-opacity=".45"/>'
           f'<stop offset="1" stop-color="{ACCENT}" stop-opacity="0"/></linearGradient></defs>',
           f'<text class="t" x="{left}" y="28">Contribution activity · last {DAYS} days ({total} contributions)</text>']
    for k in range(5):
        v = peak * k / 4
        gy = y(v)
        out.append(f'<line x1="{left}" x2="{left + pw}" y1="{gy:.1f}" y2="{gy:.1f}" stroke="{GRID}" '
                   f'stroke-opacity=".25"/><text x="{left - 8}" y="{gy + 4:.1f}" text-anchor="end">{int(v)}</text>')
    last_month = None
    for i, (d, _) in enumerate(series):
        dt = date.fromisoformat(d)
        if dt.month != last_month and (i == 0 or dt.day <= 7):
            if last_month is not None or i == 0:
                out.append(f'<text x="{x(i):.1f}" y="{h - 14}" text-anchor="middle">{dt.strftime("%b")}</text>')
            last_month = dt.month
    out.append(f'<polygon points="{area}" fill="url(#g)"/>')
    out.append(f'<polyline points="{line}" fill="none" stroke="{ACCENT}" stroke-width="2" '
               'stroke-linejoin="round" stroke-linecap="round"/>')
    for (px, py), (d, v) in zip(pts, series):
        if v:
            out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2.5" fill="{ACCENT}">'
                       f'<title>{html.escape(d)}: {v}</title></circle>')
    out.append("</svg>")
    return "\n".join(out)


def main():
    token = os.environ.get("GITHUB_TOKEN")
    counts = fetch_graphql(token) if token else fetch_public_page()
    today = date.today()
    series = []
    for i in range(DAYS - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        series.append((d, counts.get(d, 0)))
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(build_svg(series) + "\n")
    print(f"wrote {OUT}: {sum(v for _, v in series)} contributions over {DAYS} days")


if __name__ == "__main__":
    sys.exit(main())
