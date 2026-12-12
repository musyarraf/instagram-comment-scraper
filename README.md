# 📸 Instagram Comment Scraper

A Python command-line tool that collects **comments and threaded replies** from an Instagram post or Reel and exports them to **CSV, JSON, and TXT** — ready for analysis.

![Python](https://img.shields.io/badge/Python-3.9+-3776AB?style=flat-square&logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)

## About

This tool was built to support academic research on social-media text — specifically, sentiment analysis of Acehnese-language Instagram comments. It focuses on producing a clean, analysis-ready dataset: parent comments with their nested replies, usernames, timestamps, and like counts.

## Features

- 💬 **Comments + threaded replies** — parent comments and all of their nested replies
- 📊 **Three export formats** — CSV (Excel-ready), JSON (nested structure), and plain TXT
- 🛡️ **Rate limiting & retries** — configurable delay between requests and automatic backoff when Instagram returns HTTP 429
- 🔐 **Session-based auth** — uses your own full browser `Cookie` header (a lone `sessionid` is often rejected by Instagram), kept in a local `.env` file (never committed)
- ⚙️ **Flexible CLI** — limit comment count, skip replies, choose the output folder

## Requirements

- Python 3.9+
- An Instagram account (to obtain a `sessionid` cookie)

## Installation

```bash
git clone https://github.com/musyarraf/instagram-comment-scraper.git
cd instagram-comment-scraper
pip install -r requirements.txt
```

## Setup: getting your Cookie header (recommended)

Instagram often rejects a lone `sessionid`, so use the full `Cookie` header:

1. Log in to [instagram.com](https://www.instagram.com) in your browser.
2. Open DevTools (`F12`) → **Network**, tick **Disable cache**, and refresh the page.
3. Click an **xhr/fetch** request to `instagram.com`, open **Headers → Request Headers**, and copy the whole value of the **`cookie:`** line (it contains `mid`, `csrftoken`, `ds_user_id`, `sessionid`, …).
4. Create a `.env` file in this folder (copy `.env.example`) and paste it:

```env
IG_COOKIE=mid=...; csrftoken=...; ds_user_id=...; sessionid=...
```

A lone sessionid still works as a fallback (`SESSIONID=...` in `.env`, or `--sessionid`), but expect Instagram to reject it in many cases.

> ⚠️ Treat the Cookie header like a password. Never share it, screenshot a terminal or DevTools panel that shows it, or commit it to Git. The included `.gitignore` already excludes `.env`.

## Usage

```bash
# Scrape a Reel (comments + replies)
python main.py "https://www.instagram.com/reel/XXXXXXXXXXX/"

# Scrape a post, slower requests (safer against rate limits)
python main.py "https://www.instagram.com/p/XXXXXXXXXXX/" --delay 2

# Parent comments only, capped at 500
python main.py "https://www.instagram.com/p/XXXXXXXXXXX/" --no-replies --max-comments 500
```

### Options

| Option | Description | Default |
| --- | --- | --- |
| `--cookie` | Full Cookie header from your browser (recommended) | `IG_COOKIE` from `.env` |
| `--sessionid` | Instagram sessionid cookie (fallback) | `SESSIONID` from `.env` |
| `--delay` | Seconds between requests | `1.5` |
| `--max-comments` | Stop after N parent comments | no limit |
| `--no-replies` | Skip threaded replies | off |
| `--output` | Output folder | `download_comments` |

## Output

Results are saved to `download_comments/<shortcode>_<timestamp>/`:

```
download_comments/
└── DcAQuYvpnzH_20261212_133000/
    ├── comments.csv    # flat table, opens cleanly in Excel
    ├── comments.json   # nested, replies grouped under parents
    └── comments.txt    # human-readable dump
```

Each record contains: `comment_id`, `parent_id`, `is_reply`, `username`, `full_name`, `text`, `created_at` (UTC), `like_count`, and `reply_count`.

## How it works

1. The post **shortcode** is extracted from the URL and decoded into Instagram's numeric media id.
2. Parent comments are paginated from Instagram's web API.
3. For every comment with replies, its child comments are fetched and attached.
4. Everything is flattened (for CSV/TXT) or kept nested (for JSON) and written to disk.

## Disclaimer

This tool is intended for **research and educational use**. Automated access may be subject to Instagram's Terms of Use; use it responsibly, keep request rates modest, and only collect data you are permitted to process. You are responsible for how you use it.

## Author

**M. Fais Musyarraf** — Information Technology, UIN Ar-Raniry Banda Aceh

## License

[MIT](LICENSE)
