# Midterm citizen-lawsuit drops (Hukum Lingkungan, 2027)

Publishes the ten data drops for the midterm on notes.alafghani.info, each one only on its
release date, behind one shared password.

## What happens

- The drop sources sit in this public repo **encrypted** (`cls-drops/staged/*.enc`), so nobody
  can read a future drop from GitHub.
- The "Deploy to GitHub Pages" workflow now also runs on a schedule in December and January
  (00:05 and 05:05 WIB). Each run, `build.py` decrypts only the drops whose date has come,
  splits each drop into one page per party (A–J) from its "Paket per pihak" list, and encrypts
  every page with StaticCrypt under the one course password.
- Pages are built inside the workflow run only. Nothing is committed, so the Obsidian
  auto-deploy can't overwrite them, and every ordinary push also rebuilds them.
- Site layout: `/cls-2027/` (open page: party links and drop dates, no case content),
  `/cls-2027/pihak-a/` … `/cls-2027/pihak-j/` (each locked: list of files, fact file, one page
  per drop).

| Date (WIB) | Opens |
|---|---|
| Mon 14 Dec 2026 | fact files A–J + Drop 1 |
| Thu 17 Dec | Drop 2 |
| Mon 21 Dec | Drop 3 |
| Thu 24 Dec | Drop 4 |
| Mon 28 Dec | Drop 5 |
| Thu 31 Dec | Drop 6 |
| Mon 4 Jan 2027 | Drop 7 |
| Thu 7 Jan | Drop 8 |
| Mon 11 Jan | Drop 9 |
| Thu 14 Jan | Drop 10 |

Dates live in `manifest.json`. To hold a drop back, change its date there and push.

## Setup (only the lecturer does this)

1. **Two repository secrets** (GitHub → Settings → Secrets and variables → Actions):
   - `DROP_PASSWORD`: the one password students will use.
   - `DROP_STAGING_KEY`: a long random key that only the workflow and you hold, e.g. the
     output of `openssl rand -base64 32`. It is **not** the student password; it keeps future
     drops unreadable in the public repo.
2. **Stage the sources.** Copy `projects/02-Teaching/midterm-cls-2027/` from WORK-DOCS to your
   computer (never the case bible; the script refuses it anyway), then from this repo's root:

   ```bash
   export DROP_STAGING_KEY='the same value as the secret'
   bash cls-drops/stage.sh /path/to/midterm-cls-2027
   git add cls-drops/staged && git commit -m "Stage midterm drops" && git push
   ```

   Works in Git Bash on Windows, macOS or Linux (needs `openssl` and `python3`).
   Re-run it whenever you edit a drop before its date.
3. **Merge this branch** into `master`. Schedules only run from the default branch.
4. **Check once:** Actions → "Deploy to GitHub Pages" → Run workflow. The log line
   `[cls-drops] released: …` shows what is live. Before 14 Dec it says `none yet`.

## Good to know

- One password for everyone means any group that guesses another party's address
  (`pihak-b` instead of `pihak-a`) can read it. That fits the rule that groups may share
  data, but the separation between parties is by address only.
- To change the password, update `DROP_PASSWORD` and run the workflow by hand.
- GitHub can start scheduled runs late by up to an hour or so; the 05:05 run is the backup.
- "Ingat saya" keeps the password in that browser for 14 days.
- If either secret is missing the drop step skips itself and the rest of the site deploys
  as usual.

## Local test build

```bash
CLS_PLAIN_DIR=/folder/with/all/md/files CLS_TODAY=2026-12-24 \
DROP_PASSWORD=test CLS_OUT_DIR=/tmp/cls-test python3 cls-drops/build.py
```

Needs `pandoc` and Node (`npx`). `CLS_PLAIN_DIR` must hold the party fact files and drops in
one folder.
