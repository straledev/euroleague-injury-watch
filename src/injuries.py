"""Injured players from the BasketNews EuroLeague injury report.

The page has one table: team rows (team name) followed by player rows
(position, player, status, round, comment). Status is Out, Doubtful,
Uncertain or Ready.

If the site blocks the download, open the page in the browser, save it
(Ctrl+S) as injuries.html in the project folder and run again.
"""
import re
import unicodedata
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup

URL = "https://basketnews.com/news-212393-euroleague-injury-report-updated.html"
STATUSES = {"out", "doubtful", "uncertain", "ready"}
SKIP = {"out", "doubtful"}          # these are left out of the lineup automatically

# words in BasketNews team names -> Dunkest team codes
TEAM_WORDS = {
    "efes": "EFS", "milan": "MIL", "besiktas": "BJK", "zvezda": "CZV", "dubai": "DUB",
    "barcelona": "BAR", "fenerbahce": "FBT", "hapoel": "HTA", "baskonia": "KBA",
    "maccabi": "MTA", "monaco": "ASV", "bayern": "BAY", "olympiacos": "OLY",
    "panathinaikos": "PAO", "paris": "PAR", "partizan": "PBB", "real madrid": "RMB",
    "valencia": "VBC", "virtus": "VIR", "zalgiris": "ZAL",
}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z ]", "", s.lower().replace("-", " ")).strip()


def team_code(text: str) -> str | None:
    t = norm(text)
    for word, code in TEAM_WORDS.items():
        if word in t:
            return code
    return None


def fetch_html(root: Path, live: bool = False) -> str:
    saved = root / "injuries.html"
    if saved.exists() and not live:
        return saved.read_text(encoding="utf-8", errors="ignore")
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                             "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
               "Accept-Language": "en-US,en;q=0.9"}
    r = requests.get(URL, headers=headers, timeout=30)
    r.raise_for_status()
    return r.text


def parse(html: str) -> pd.DataFrame:
    soup = BeautifulSoup(html, "html.parser")
    rows, team = [], None
    for tr in soup.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
        cells_l = [c.lower() for c in cells]
        idx = next((i for i, c in enumerate(cells_l) if c in STATUSES), None)
        if idx is None or idx == 0:
            code = team_code(" ".join(cells))
            if code and len([c for c in cells if c]) <= 3:      # a team heading row
                team = code
            continue
        player = cells[idx - 1]
        if not player or team is None:
            continue
        rows.append({"team": team, "player": player, "status": cells[idx].title(),
                     "comment": cells[-1] if len(cells) > idx + 2 else ""})
    return pd.DataFrame(rows, columns=["team", "player", "status", "comment"])


def match(report: pd.DataFrame, fantasy: pd.DataFrame) -> pd.DataFrame:
    """Add the fantasy name ('J. Nebo') to each injured player, by team + initial + last name."""
    names = []
    for r in report.itertuples():
        full = norm(r.player)
        hit = None
        for f in fantasy[(fantasy["team"] == r.team) & ~fantasy["is_coach"]].itertuples():
            initial, _, last = f.player.partition(". ")
            last = norm(last or f.player)
            if last and (full == last or full.endswith(" " + last)) and full[:1] == norm(initial)[:1]:
                hit = f.player
                break
        names.append(hit)
    out = report.copy()
    out["fantasy_name"] = names
    return out


def injured(root: Path, fantasy: pd.DataFrame) -> tuple[set[str], pd.DataFrame]:
    """(fantasy names to leave out, full report). Never stops the run: on failure returns nothing."""
    try:
        report = match(parse(fetch_html(root)), fantasy)
    except Exception as e:                     # site down, blocked, page changed
        print(f"Injury report not loaded ({e.__class__.__name__}: {e}). "
              "Save the page as injuries.html in the project folder, or use excluded.txt.")
        return set(), pd.DataFrame()
    if report.empty:
        print("Injury report: no players found (the page layout may have changed). Use excluded.txt.")
        return set(), report
    report.to_csv(root / "injuries_found.csv", index=False)
    out = set(report.loc[report["status"].str.lower().isin(SKIP), "fantasy_name"].dropna())
    return out, report
