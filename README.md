# euroleague-injury-watch

Checks the [BasketNews EuroLeague injury report](https://basketnews.com/news-212393-euroleague-injury-report-updated.html)
every 5 minutes with GitHub Actions and sends a Telegram message when a player's status changes.

- 🚑 a player goes **Out** or **Doubtful** (or appears on the report with that status)
- ⚠️ a player becomes **Uncertain**
- ✅ a player is **Ready** again or leaves the report
- ⭐ the player is in your fantasy team (`my_team.txt`)

The last known report is kept in `injuries_state.csv`; a commit is made only when it changes.
If the page can't be read three times in a row, you get a warning message.

## Setup

1. Create a Telegram bot with @BotFather and get your chat id.
2. Repo **Settings → Secrets and variables → Actions**: add `TELEGRAM_TOKEN` and `TELEGRAM_CHAT_ID`.
3. **Actions** tab → *injury-watch* → **Run workflow** once. The first run only saves the report.

Run locally: `python -m src.injury_watch --every 3` (reads `.env`), test: `python -m src.injury_watch --test`.
