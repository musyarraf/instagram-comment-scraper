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
- 🔐 **Session-based auth** — copy cookie values one by one from DevTools → Application → Cookies into a local `.env` file (never committed); a lone `sessionid` is often rejected by Instagram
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

## Setup: ambil cookie dari tab Application (cara paling mudah)

Instagram sering menolak `sessionid` sendirian, jadi kita pakai beberapa cookie sekaligus. Ambilnya dari tab **Application** — tidak perlu tab Network.

1. Login ke [instagram.com](https://www.instagram.com) di Chrome.
2. Tekan **F12** untuk membuka DevTools, lalu klik tab **Application**.
3. Di menu sebelah kiri, buka **Storage → Cookies → https://www.instagram.com**.
4. Muncul tabel **Name | Value**. Cari baris-baris ini, lalu copy **Value**-nya satu per satu (klik dua kali di sel Value, lalu Ctrl+C):
   - `sessionid` — **wajib**
   - `csrftoken` — **wajib**
   - `ds_user_id` — **wajib**
   - `mid` — **wajib**
   - `ig_did` dan `datr` — isi kalau ada
5. Di folder scraper ini, buat file `.env` (copy dari `.env.example`):

   Di Windows (cmd): `copy .env.example .env`, lalu buka dengan `notepad .env`.

6. Paste tiap Value setelah tanda `=` di baris yang sesuai, contoh bentuknya:

```env
SESSIONID=isi_value_sessionid
CSRFTOKEN=isi_value_csrftoken
DS_USER_ID=isi_value_ds_user_id
MID=isi_value_mid
IG_DID=isi_value_ig_did
DATR=isi_value_datr
```

7. Simpan (**Ctrl+S**), tutup Notepad. Selesai — lanjut ke Usage di bawah.

> ⚠️ **Penting:** nilai cookie itu sama seperti kunci akun Instagram kamu. Jangan screenshot DevTools/terminal yang menampilkannya, jangan kirim ke siapa pun, dan jangan upload file `.env` ke GitHub. Setelah selesai scraping di komputer bersama, hapus file `.env` dan logout dari Instagram di browser komputer itu. Kalau cookie sempat terlihat orang lain, segera logout dari Instagram untuk mematikannya, lalu login lagi dan copy cookie yang baru.

### Cara alternatif: tab Network

Kalau kamu paham tab Network, seluruh header Cookie bisa dipaste sekaligus dalam satu baris `IG_COOKIE=...` di `.env` (F12 → Network → centang **Disable cache** → refresh → klik request **xhr/fetch** → Headers → Request Headers → copy baris `cookie:`). Kalau `IG_COOKIE` terisi, baris-baris satuan di atas boleh dikosongkan.

## Usage

### Cara 1: Mode interaktif (paling mudah) ⭐

Cukup jalankan tanpa argumen apa pun:

```bash
python main.py
```

Program akan memandu kamu langkah demi langkah dalam Bahasa Indonesia:

1. **Pertama kali saja:** diminta paste cookie dari tab Application (lihat Setup di atas). Nilai yang ditempel **tidak terlihat di layar**, lalu tersimpan otomatis ke `.env` — lain kali tidak perlu isi lagi.
2. Masukkan **URL postingan/Reel** saat diminta.
3. Pilih **kecepatan** (Enter = Normal, aman).
4. Komentar dan balasan diambil otomatis, hasil tersimpan di folder `download_comments/`.

Di Windows, kamu juga bisa **klik dua kali file `run.bat`** — kebutuhan terinstall otomatis dan mode interaktif langsung jalan, tanpa mengetik perintah apa pun.

### Cara 2: Langsung dengan argumen URL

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
| `--cookie` | Full Cookie header from your browser (alternative) | `IG_COOKIE`, or individual `SESSIONID`/`CSRFTOKEN`/`DS_USER_ID`/`MID` values from `.env` |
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
