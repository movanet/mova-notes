#!/usr/bin/env python3
"""Build the password-protected pages for the midterm citizen-lawsuit drops.

Runs inside the "Deploy to GitHub Pages" workflow, before the site is uploaded.
It never commits anything: pages are built into the runner's copy of docs/ only.

For every drop whose release date (Asia/Jakarta) is today or earlier it:
  1. decrypts the staged source (cls-drops/staged/<file>.enc) with DROP_STAGING_KEY,
  2. splits it into one page per party (A-J), using the drop's "Paket per pihak" list,
  3. converts each page to HTML with pandoc,
  4. encrypts each page with StaticCrypt under DROP_PASSWORD (one password for all),
  5. writes the result to docs/<site_path>/pihak-<x>/.

Drops whose date has not come yet are never decrypted, so their text is not on the site.

Environment:
  DROP_STAGING_KEY  key the staged .enc files were encrypted with (repository secret)
  DROP_PASSWORD     the one password students type (repository secret)
  CLS_TODAY         optional YYYY-MM-DD, only for a local test build
  CLS_PLAIN_DIR     optional folder of plain .md sources, only for a local test build
                    (then DROP_STAGING_KEY is not needed)
  CLS_OUT_DIR       optional output folder (default: docs/<site_path>)

If a secret is missing the script prints a note and exits 0, so the normal
site deployment still goes ahead without the drop pages.
"""

import datetime as dt
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
MANIFEST = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
STATICRYPT = "staticrypt@3.5.4"
# Public, not secret: a fixed salt lets "Ingat saya" work across all drop pages.
SALT = "a82b6c2652f315c9fe2163ab0402ed94"

HEADING_RE = re.compile(r"^## +(.*)$")
ID_RE = re.compile(r"^((?:PUB|D\d{1,2})-\d{1,2})\.?\s+(.*)$")
PACK_RE = re.compile(r"^-\s+(?:\*\*)?([A-J])\b[^:]*:(?:\*\*)?\s*(.*)$")

MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
          "Agustus", "September", "Oktober", "November", "Desember"]
DAYS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]

CSS = """
body{max-width:52rem;margin:2rem auto;padding:0 1rem;font-family:Georgia,serif;line-height:1.55;color:#1d1d1d}
h1,h2,h3{font-family:system-ui,sans-serif;line-height:1.25}
table{border-collapse:collapse;margin:1rem 0;font-size:.92rem;display:block;overflow-x:auto}
th,td{border:1px solid #bbb;padding:.3rem .5rem;vertical-align:top}
th{background:#f0f0f0}
blockquote{border-left:4px solid #ccc;margin-left:0;padding-left:1rem;color:#444}
.note{background:#fff8e1;border:1px solid #f0d58c;padding:.6rem .8rem}
nav a{margin-right:1rem}
"""


def log(msg):
    print(f"[cls-drops] {msg}", flush=True)


def today():
    if os.environ.get("CLS_TODAY"):
        return dt.date.fromisoformat(os.environ["CLS_TODAY"])
    return dt.datetime.now(ZoneInfo(MANIFEST["timezone"])).date()


def long_date(d):
    return f"{DAYS[d.weekday()]}, {d.day} {MONTHS[d.month - 1]} {d.year}"


def strip_frontmatter(text):
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            return text[end + 5:]
    return text


def load_source(name, workdir):
    """Return the plain markdown of a staged file, or None if it is not there."""
    plain_dir = os.environ.get("CLS_PLAIN_DIR")
    if plain_dir:
        p = Path(plain_dir) / name
        return strip_frontmatter(p.read_text(encoding="utf-8")) if p.exists() else None
    enc = ROOT / "staged" / f"{name}.enc"
    if not enc.exists():
        return None
    out = Path(workdir) / name
    subprocess.run(
        ["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "200000",
         "-in", str(enc), "-out", str(out), "-pass", "env:DROP_STAGING_KEY"],
        check=True)
    return strip_frontmatter(out.read_text(encoding="utf-8"))


def parse_drop(text):
    """Split a drop into title, intro lines, documents by id, and the party packs."""
    lines = text.splitlines()
    title, intro, docs, packs = "", [], {}, {}
    current, buf, in_packs = None, [], False

    def flush():
        if current is not None:
            docs[current[0]] = (current[1], "\n".join(buf).strip())

    for line in lines:
        m = HEADING_RE.match(line)
        if m:
            flush()
            buf = []
            heading = m.group(1).strip()
            if heading.lower().startswith("paket per pihak"):
                current, in_packs = None, True
                continue
            in_packs = False
            idm = ID_RE.match(heading)
            current = (idm.group(1), heading) if idm else (heading, heading)
            continue
        if in_packs:
            pm = PACK_RE.match(line.strip())
            if pm:
                ids = pm.group(2).strip()
                packs[pm.group(1)] = [] if "tidak ada" in ids.lower() else \
                    [x.strip().rstrip(".") for x in ids.split(",") if x.strip()]
            continue
        if current is not None:
            buf.append(line)
        elif line.startswith("# ") and not title:
            title = line[2:].strip()
        elif line.strip() and not line.startswith("|") and line.strip() != "---":
            intro.append(line.strip())
    flush()
    return title, intro, docs, packs


def write_page(path, title, body_md, workdir):
    """Markdown -> standalone HTML with pandoc."""
    md = Path(workdir) / (path.stem + "-" + path.parent.name + ".md")
    md.write_text(body_md, encoding="utf-8")
    css = Path(workdir) / "style.html"
    css.write_text(f'<meta name="robots" content="noindex,nofollow">\n<style>{CSS}</style>\n',
                   encoding="utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["pandoc", str(md), "-f", "gfm", "-t", "html5", "--standalone",
         "--metadata", f"title={title}", "--variable", "lang=id",
         "--include-in-header", str(css), "-o", str(path)],
        check=True)


def encrypt_tree(src, dst, password):
    """Encrypt every HTML page under src into dst, keeping the folder layout."""
    env = dict(os.environ, STATICRYPT_PASSWORD=password)
    for party_dir in sorted(p for p in src.iterdir() if p.is_dir()):
        files = sorted(str(f) for f in party_dir.glob("*.html"))
        if not files:
            continue
        subprocess.run(
            ["npx", "--yes", STATICRYPT, *files,
             "-d", str(dst / party_dir.name), "--short", "-c", "false", "-s", SALT,
             "--remember", "14",
             "--template-title", "Halaman terkunci",
             "--template-instructions", "Masukkan kata sandi mata kuliah untuk membuka berkas ini.",
             "--template-button", "BUKA",
             "--template-placeholder", "Kata sandi",
             "--template-remember", "Ingat saya di perangkat ini",
             "--template-error", "Kata sandi salah."],
            check=True, env=env, stdout=subprocess.DEVNULL)


def main():
    password = os.environ.get("DROP_PASSWORD", "")
    if not password:
        log("DROP_PASSWORD is not set; skipping drop pages.")
        return 0
    if not os.environ.get("CLS_PLAIN_DIR") and not os.environ.get("DROP_STAGING_KEY"):
        log("DROP_STAGING_KEY is not set; skipping drop pages.")
        return 0

    now = today()
    site_path = MANIFEST["site_path"]
    out_dir = Path(os.environ.get("CLS_OUT_DIR") or REPO / "docs" / site_path)
    parties = MANIFEST["parties"]
    log(f"build date {now.isoformat()} ({MANIFEST['timezone']})")

    work = Path(tempfile.mkdtemp(prefix="cls-drops-"))
    plain = work / "plain"
    src = work / "pages"
    plain.mkdir()
    src.mkdir()
    released = []  # (drop, title, packs)
    try:
        ff_release = dt.date.fromisoformat(MANIFEST["fact_files"]["release"])
        fact_files = {}
        if now >= ff_release:
            for x in parties:
                text = load_source(MANIFEST["fact_files"]["pattern"].format(party=x), plain)
                if text is None:
                    log(f"fact file {x} not staged; skipped")
                    continue
                fact_files[x] = text

        for drop in MANIFEST["drops"]:
            rel = dt.date.fromisoformat(drop["release"])
            if rel > now:
                continue
            text = load_source(drop["file"], plain)
            if text is None:
                log(f"{drop['id']} is due but not staged; skipped")
                continue
            title, intro, docs, packs = parse_drop(text)
            released.append((drop, title or drop["id"], packs))

            for x, label in parties.items():
                ids = packs.get(x, [])
                parts = [f"[Daftar berkas pihak {x}](index.html)\n", f"# {title}\n",
                         f"*Pihak {x}: {label}*\n"]
                parts += [f"{line}\n" for line in intro]
                if not ids:
                    parts.append("Tidak ada dokumen baru untuk pihak ini pada drop ini.\n")
                for doc_id in ids:
                    if doc_id.startswith("FF-"):
                        parts.append(f"## {doc_id}. Berkas fakta pihak {x}\n\n"
                                     f"Lihat [berkas fakta pihak {x}](berkas-fakta.html).\n")
                    elif doc_id in docs:
                        heading, body = docs[doc_id]
                        parts.append(f"## {heading}\n\n{body}\n")
                    else:
                        log(f"{drop['id']}: party {x} lists {doc_id}, which is not in the drop")
                write_page(src / f"pihak-{x.lower()}" / f"{drop['id'].lower()}.html",
                           f"{title}: pihak {x}", "\n".join(parts), work)

        for x, label in parties.items():
            if x in fact_files:
                write_page(src / f"pihak-{x.lower()}" / "berkas-fakta.html",
                           f"Berkas fakta pihak {x}",
                           f"[Daftar berkas pihak {x}](index.html)\n\n" + fact_files[x], work)
            rows = [f"# Pihak {x}: {label}\n",
                    "Dokumen fiktif untuk keperluan perkuliahan Hukum Lingkungan.\n"]
            if x in fact_files:
                rows.append(f"- [Berkas fakta pihak {x}](berkas-fakta.html)")
            for drop, title, packs in released:
                n = len(packs.get(x, []))
                rows.append(f"- [{title}]({drop['id'].lower()}.html)"
                            + ("" if n else " (tidak ada dokumen baru)"))
            upcoming = [d for d in MANIFEST["drops"] if dt.date.fromisoformat(d["release"]) > now]
            if upcoming:
                rows.append("\nDrop berikutnya dibuka pada:\n")
                rows += [f"- {long_date(dt.date.fromisoformat(d['release']))}" for d in upcoming]
            write_page(src / f"pihak-{x.lower()}" / "index.html",
                       f"Pihak {x}: daftar berkas", "\n".join(rows) + "\n", work)

        if out_dir.exists():
            shutil.rmtree(out_dir)
        out_dir.mkdir(parents=True)
        if released or fact_files:
            encrypt_tree(src, out_dir, password)

        # Open landing page: links and dates only, no case content.
        links = "\n".join(
            f'<li><a href="pihak-{x.lower()}/index.html">Pihak {x}</a>: {html.escape(label)}</li>'
            for x, label in parties.items())
        dates = "\n".join(
            f"<li>{d['id']}: {long_date(dt.date.fromisoformat(d['release']))}</li>"
            for d in MANIFEST["drops"])
        (out_dir / "index.html").write_text(f"""<!DOCTYPE html>
<html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>{html.escape(MANIFEST['course'])}</title><style>{CSS}</style></head>
<body><h1>{html.escape(MANIFEST['course'])}</h1>
<p>Setiap pihak membuka halamannya dengan kata sandi mata kuliah. Drop baru terbuka pada tanggalnya (WIB).</p>
<ul>{links}</ul>
<h2>Jadwal drop</h2><ul>{dates}</ul>
</body></html>
""", encoding="utf-8")
        log(f"released: {', '.join(d['id'] for d, _, _ in released) or 'none yet'}; "
            f"fact files: {'yes' if fact_files else 'not yet'}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
