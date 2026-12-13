#!/usr/bin/env python3
"""
Instagram Comment Scraper
=========================

A command-line tool to collect comments and threaded replies from an
Instagram post or Reel, and export them to CSV, JSON, and TXT.

Built for academic research on social-media text (sentiment analysis),
where a clean, analysis-ready comment dataset is needed.

Author : M. Fais Musyarraf
License: MIT

Usage:
    python main.py            (mode interaktif, paling mudah)
    python main.py "https://www.instagram.com/reel/XXXXXXXXXXX/"
    python main.py "https://www.instagram.com/p/XXXXXXXXXXX/" --delay 2
    python main.py <url> --no-replies --max-comments 500

Authentication:
    Instagram often rejects a lone `sessionid`, so the recommended option
    is the full `Cookie` header from your browser (DevTools > Network >
    an xhr/fetch request > Request Headers > `cookie:`). Put it in a `.env`
    file as `IG_COOKIE=...` (see `.env.example`) or pass `--cookie`.
    A lone `sessionid` (`SESSIONID` in `.env`, or `--sessionid`) still
    works as a fallback. Never commit either value to Git, and never
    screenshot a terminal that shows them.
"""

from __future__ import annotations

import argparse
import getpass
import csv
import json
import os
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

import requests

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv is optional
    pass


# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #

# Public web app id used by instagram.com itself.
IG_APP_ID = "936619743392459"
API_BASE = "https://www.instagram.com/api/v1"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

# Alphabet Instagram uses to encode media ids into shortcodes.
_SHORTCODE_ALPHABET = (
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "abcdefghijklmnopqrstuvwxyz"
    "0123456789-_"
)

SHORTCODE_RE = re.compile(
    r"instagram\.com/(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)"
)


# --------------------------------------------------------------------------- #
# Data model
# --------------------------------------------------------------------------- #


@dataclass
class Comment:
    """One Instagram comment (or reply)."""

    comment_id: str
    username: str
    full_name: str
    text: str
    created_at: str  # ISO-8601, UTC
    like_count: int
    reply_count: int
    is_reply: bool = False
    parent_id: Optional[str] = None
    replies: list["Comment"] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def extract_shortcode(url: str) -> str:
    """Pull the post shortcode out of an Instagram URL."""
    match = SHORTCODE_RE.search(url)
    if not match:
        raise ValueError(
            "Could not find a post shortcode in that URL. "
            "Expected something like https://www.instagram.com/reel/XXXX/ "
            "or https://www.instagram.com/p/XXXX/"
        )
    return match.group(1)


def shortcode_to_media_id(shortcode: str) -> int:
    """Decode an Instagram shortcode into its numeric media id."""
    media_id = 0
    for char in shortcode:
        media_id = media_id * 64 + _SHORTCODE_ALPHABET.index(char)
    return media_id


def _iso_from_epoch(epoch_seconds: int) -> str:
    return datetime.fromtimestamp(epoch_seconds, tz=timezone.utc).isoformat()


def _parse_comment(raw: dict, *, is_reply: bool, parent_id: Optional[str]) -> Comment:
    user = raw.get("user") or {}
    return Comment(
        comment_id=str(raw.get("pk", "")),
        username=user.get("username", ""),
        full_name=user.get("full_name", ""),
        text=(raw.get("text") or "").strip(),
        created_at=_iso_from_epoch(int(raw.get("created_at", 0))),
        like_count=int(raw.get("comment_like_count", 0)),
        reply_count=int(raw.get("child_comment_count", 0)),
        is_reply=is_reply,
        parent_id=parent_id,
    )


# --------------------------------------------------------------------------- #
# Scraper
# --------------------------------------------------------------------------- #


def parse_cookie_header(header: str) -> dict[str, str]:
    """Parse a full browser `Cookie:` header into a name -> value dict.

    Accepts the header with or without a leading ``cookie:`` label, and
    keeps values exactly as sent (e.g. ``%3A`` in a sessionid stays as is).
    """
    text = header.strip()
    if text.lower().startswith("cookie:"):
        text = text[len("cookie:"):].strip()
    cookies: dict[str, str] = {}
    for part in text.split(";"):
        name, sep, value = part.partition("=")
        name = name.strip()
        if sep and name:
            cookies[name] = value.strip()
    return cookies



# Individual cookie values copied one-by-one from DevTools > Application >
# Storage > Cookies. Map: .env variable -> Instagram cookie name.
_INDIVIDUAL_COOKIE_ENV = {
    "SESSIONID": "sessionid",
    "CSRFTOKEN": "csrftoken",
    "DS_USER_ID": "ds_user_id",
    "MID": "mid",
    "IG_DID": "ig_did",
    "DATR": "datr",
    "IG_NRCB": "ig_nrcb",
    "PS_L": "ps_l",
    "PS_N": "ps_n",
    "WD": "wd",
    "RUR": "rur",
    "DPR": "dpr",
}


def cookie_header_from_env() -> str:
    """Build a Cookie header from individual values in the environment.

    Lets users copy each cookie separately from the browser's Application
    tab instead of copying the whole Cookie header from the Network tab.
    Placeholder values from .env.example are ignored.
    """
    parts = []
    for env_name, cookie_name in _INDIVIDUAL_COOKIE_ENV.items():
        value = os.getenv(env_name, "").strip()
        if value and "..." not in value and not value.startswith("your_"):
            parts.append(f"{cookie_name}={value}")
    return "; ".join(parts)


class InstagramCommentScraper:
    """Collects comments and replies for a single Instagram post."""

    def __init__(
        self,
        sessionid: str = "",
        *,
        cookie_header: str = "",
        delay: float = 1.5,
        max_retries: int = 4,
        timeout: int = 30,
    ) -> None:
        cookies = parse_cookie_header(cookie_header) if cookie_header else {}
        if sessionid and "sessionid" not in cookies:
            cookies["sessionid"] = sessionid
        if "sessionid" not in cookies:
            raise ValueError(
                "No Instagram session provided. Fill SESSIONID (and "
                "ideally CSRFTOKEN, DS_USER_ID, MID) in your .env file "
                "from DevTools > Application > Cookies, or set IG_COOKIE "
                "to the full Cookie header."
            )
        self.delay = delay
        self.max_retries = max_retries
        self.timeout = timeout

        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "x-ig-app-id": IG_APP_ID,
                "x-asbd-id": "129477",
                "x-ig-www-claim": "0",
                "x-requested-with": "XMLHttpRequest",
                "Accept": "*/*",
                "Accept-Language": "en-US,en;q=0.9",
                "Referer": "https://www.instagram.com/",
            }
        )
        for name, value in cookies.items():
            self.session.cookies.set(name, value, domain=".instagram.com")
        if cookies.get("csrftoken"):
            self.session.headers["x-csrftoken"] = cookies["csrftoken"]

    # -- low-level request with retry / backoff ---------------------------- #

    def _get_json(self, url: str, params: Optional[dict] = None) -> dict:
        wait = self.delay
        for attempt in range(1, self.max_retries + 1):
            response = self.session.get(url, params=params, timeout=self.timeout)

            if response.status_code == 200:
                try:
                    return response.json()
                except ValueError:
                    final_path = response.url.split("instagram.com", 1)[-1]
                    content_type = response.headers.get("content-type", "?")
                    raise RuntimeError(
                        "Instagram returned a non-JSON response "
                        f"(final URL path: {final_path}, "
                        f"content-type: {content_type}). This usually "
                        "means the cookie is expired/incomplete or "
                        "Instagram served a login/checkpoint page — log "
                        "in again in your browser and copy a fresh, "
                        "complete Cookie header."
                    ) from None

            if response.status_code in (401, 403):
                raise RuntimeError(
                    "Instagram rejected the session (HTTP "
                    f"{response.status_code}). Your sessionid is likely "
                    "expired or invalid — copy a fresh one from your "
                    "browser after logging in."
                )

            if response.status_code == 429:
                print(
                    f"  Rate limited (429). Waiting {wait:.0f}s "
                    f"(attempt {attempt}/{self.max_retries})..."
                )
                time.sleep(wait)
                wait *= 2
                continue

            raise RuntimeError(
                f"Request failed with HTTP {response.status_code}: "
                f"{response.text[:200]}"
            )

        raise RuntimeError("Gave up after repeated rate-limit responses.")

    # -- comment pagination ------------------------------------------------- #

    def _iter_parent_comments(self, media_id: int) -> Iterator[Comment]:
        url = f"{API_BASE}/media/{media_id}/comments/"
        params: dict = {
            "can_support_threading": "true",
            "permalink_enabled": "false",
        }
        while True:
            data = self._get_json(url, params=params)
            for raw in data.get("comments", []):
                yield _parse_comment(raw, is_reply=False, parent_id=None)

            next_min_id = data.get("next_min_id")
            if not data.get("has_more_comments") or not next_min_id:
                break
            params["min_id"] = next_min_id
            time.sleep(self.delay)

    def _fetch_replies(self, media_id: int, parent: Comment) -> list[Comment]:
        url = (
            f"{API_BASE}/media/{media_id}/comments/"
            f"{parent.comment_id}/child_comments/"
        )
        params: dict = {}
        replies: list[Comment] = []
        while True:
            data = self._get_json(url, params=params)
            for raw in data.get("child_comments", []):
                replies.append(
                    _parse_comment(
                        raw, is_reply=True, parent_id=parent.comment_id
                    )
                )

            next_min_id = data.get("next_min_id")
            has_more = data.get("has_more_tail_child_comments") or data.get(
                "has_more_head_child_comments"
            )
            if not has_more or not next_min_id:
                break
            params["min_id"] = next_min_id
            time.sleep(self.delay)
        return replies

    # -- public API --------------------------------------------------------- #

    def scrape(
        self,
        url: str,
        *,
        include_replies: bool = True,
        max_comments: Optional[int] = None,
    ) -> tuple[str, list[Comment]]:
        """Scrape one post. Returns (shortcode, comments)."""
        shortcode = extract_shortcode(url)
        media_id = shortcode_to_media_id(shortcode)
        print(f"Post shortcode : {shortcode}")
        print(f"Media id       : {media_id}")

        comments: list[Comment] = []
        for comment in self._iter_parent_comments(media_id):
            comments.append(comment)
            if len(comments) % 50 == 0:
                print(f"  Collected {len(comments)} comments...")
            if max_comments and len(comments) >= max_comments:
                print(f"  Reached --max-comments={max_comments}, stopping.")
                break

        print(f"Parent comments: {len(comments)}")

        if include_replies:
            with_replies = [c for c in comments if c.reply_count > 0]
            print(f"Fetching replies for {len(with_replies)} comments...")
            total_replies = 0
            for parent in with_replies:
                parent.replies = self._fetch_replies(media_id, parent)
                total_replies += len(parent.replies)
                time.sleep(self.delay)
            print(f"Replies        : {total_replies}")

        return shortcode, comments


# --------------------------------------------------------------------------- #
# Exporters
# --------------------------------------------------------------------------- #


def _flatten(comments: list[Comment]) -> list[Comment]:
    """Parent comments followed by their replies, in reading order."""
    rows: list[Comment] = []
    for comment in comments:
        rows.append(comment)
        rows.extend(comment.replies)
    return rows


def export_all(shortcode: str, comments: list[Comment], out_dir: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = out_dir / f"{shortcode}_{stamp}"
    target.mkdir(parents=True, exist_ok=True)

    rows = _flatten(comments)

    # CSV — utf-8-sig so Excel opens it with the right encoding.
    csv_path = target / "comments.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "comment_id",
                "parent_id",
                "is_reply",
                "username",
                "full_name",
                "text",
                "created_at",
                "like_count",
                "reply_count",
            ]
        )
        for c in rows:
            writer.writerow(
                [
                    c.comment_id,
                    c.parent_id or "",
                    int(c.is_reply),
                    c.username,
                    c.full_name,
                    c.text,
                    c.created_at,
                    c.like_count,
                    c.reply_count,
                ]
            )

    # JSON — nested, keeps the reply structure.
    json_path = target / "comments.json"
    with json_path.open("w", encoding="utf-8") as fh:
        json.dump(
            [asdict(c) for c in comments], fh, ensure_ascii=False, indent=2
        )

    # TXT — quick human-readable dump.
    txt_path = target / "comments.txt"
    with txt_path.open("w", encoding="utf-8") as fh:
        for c in rows:
            indent = "    ↳ " if c.is_reply else ""
            fh.write(f"{indent}@{c.username}: {c.text}\n")

    return target



# --------------------------------------------------------------------------- #
# Mode interaktif (paling mudah)
# --------------------------------------------------------------------------- #

_REQUIRED_COOKIES = ["SESSIONID", "CSRFTOKEN", "DS_USER_ID", "MID"]
_OPTIONAL_COOKIES = ["IG_DID", "DATR", "IG_NRCB", "PS_L", "PS_N", "WD", "RUR", "DPR"]


def _env_value_ok(name: str) -> bool:
    value = os.getenv(name, "").strip()
    return bool(value) and "..." not in value and not value.startswith("your_")


def _save_env(values: dict[str, str]) -> None:
    lines = [
        "# File ini berisi cookie Instagram kamu. JANGAN dibagikan,",
        "# jangan di-screenshot, jangan di-upload ke GitHub.",
    ]
    for name in _REQUIRED_COOKIES + _OPTIONAL_COOKIES:
        lines.append(f"{name}={values.get(name, '')}")
    Path(".env").write_text("\n".join(lines) + "\n", encoding="utf-8")


def setup_cookie_interaktif() -> None:
    """Panduan isi cookie dari tab Application, disimpan ke .env.

    Nilai yang ditempel tidak ditampilkan di layar (getpass), jadi aman
    dari screenshot terminal.
    """
    print()
    print("=== Setup cookie Instagram (sekali saja) ===")
    print("1. Login instagram.com di Chrome.")
    print("2. Tekan F12, klik tab Application.")
    print("3. Menu kiri: Storage > Cookies > https://www.instagram.com")
    print("4. Copy Value dari baris yang diminta, lalu paste di sini.")
    print("   (Nilai yang kamu paste TIDAK akan terlihat di layar.)")
    print()
    values: dict[str, str] = {}
    labels = {
        "SESSIONID": "sessionid (wajib)",
        "CSRFTOKEN": "csrftoken (wajib)",
        "DS_USER_ID": "ds_user_id (wajib)",
        "MID": "mid (wajib)",
        "IG_DID": "ig_did (boleh kosong, tekan Enter)",
        "DATR": "datr (boleh kosong, tekan Enter)",
        "IG_NRCB": "ig_nrcb (boleh kosong, tekan Enter)",
        "PS_L": "ps_l (boleh kosong, tekan Enter)",
        "PS_N": "ps_n (boleh kosong, tekan Enter)",
        "WD": "wd (boleh kosong, tekan Enter)",
        "RUR": "rur (boleh kosong, tekan Enter)",
        "DPR": "dpr (boleh kosong, tekan Enter)",
    }
    for name in _REQUIRED_COOKIES + _OPTIONAL_COOKIES:
        while True:
            value = getpass.getpass(f"Paste Value {labels[name]}: ").strip()
            if value or name in _OPTIONAL_COOKIES:
                values[name] = value
                os.environ[name] = value
                break
            print("  Ini wajib diisi, coba lagi.")
    _save_env(values)
    print()
    print("Cookie tersimpan di file .env. Lain kali tidak perlu isi lagi.")
    print("Ingat: jangan screenshot file .env, dan hapus file itu")
    print("setelah selesai scraping di komputer bersama.")


def mode_interaktif(args: argparse.Namespace) -> None:
    """Tanya URL dan kecepatan, setup cookie bila belum ada."""
    print("=" * 56)
    print("  Instagram Comment Scraper — Mode Interaktif")
    print("=" * 56)
    if not all(_env_value_ok(name) for name in _REQUIRED_COOKIES):
        setup_cookie_interaktif()
    else:
        print("Cookie ditemukan di .env, memakai sesi yang tersimpan.")
    print()
    while True:
        url = input("Masukkan URL postingan/Reel Instagram: ").strip()
        if "instagram.com" in url:
            args.url = url
            break
        print("  URL tidak valid, harus dari instagram.com. Coba lagi.")
    pilihan = input(
        "Kecepatan: [1] Normal (aman)  [2] Lambat (paling aman)  "
        "[3] Cepat — pilih 1/2/3, Enter = 1: "
    ).strip()
    args.delay = {"2": 3.0, "3": 0.8}.get(pilihan, 1.5)
    print()
    print("Mulai mengambil komentar, tunggu sebentar...")


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Collect comments and threaded replies from an Instagram "
            "post or Reel and export them to CSV, JSON, and TXT."
        )
    )
    parser.add_argument(
        "url",
        nargs="?",
        default=None,
        help="Instagram post/Reel URL (kosongkan untuk mode interaktif)",
    )
    parser.add_argument(
        "--cookie",
        default=os.getenv("IG_COOKIE", ""),
        help=(
            "Full Cookie header from your browser (recommended; "
            "default: IG_COOKIE from .env)"
        ),
    )
    parser.add_argument(
        "--sessionid",
        default=os.getenv("SESSIONID", ""),
        help="Instagram sessionid cookie (fallback; default: SESSIONID from .env)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.5,
        help="Seconds to wait between requests (default: 1.5)",
    )
    parser.add_argument(
        "--max-comments",
        type=int,
        default=None,
        help="Stop after this many parent comments",
    )
    parser.add_argument(
        "--no-replies",
        action="store_true",
        help="Only collect parent comments, skip replies",
    )
    parser.add_argument(
        "--output",
        default="download_comments",
        help="Output folder (default: download_comments)",
    )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    if not args.url:
        try:
            mode_interaktif(args)
        except (EOFError, KeyboardInterrupt):
            print("\nDibatalkan.")
            return 1

    try:
        cookie_header = args.cookie or cookie_header_from_env()
        scraper = InstagramCommentScraper(
            args.sessionid, cookie_header=cookie_header, delay=args.delay
        )
        shortcode, comments = scraper.scrape(
            args.url,
            include_replies=not args.no_replies,
            max_comments=args.max_comments,
        )
    except (ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except requests.RequestException as exc:
        print(f"Network error: {exc}", file=sys.stderr)
        return 1

    if not comments:
        print("No comments found for this post.")
        return 0

    target = export_all(shortcode, comments, Path(args.output))
    total = len(_flatten(comments))
    print(f"\nDone. Saved {total} comments/replies to: {target}")
    print("  - comments.csv  (Excel-ready)")
    print("  - comments.json (nested structure)")
    print("  - comments.txt  (plain text)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
