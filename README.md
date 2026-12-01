# Trekker

وين نروح اليوم؟ الجواب عندنا.

- Web app: `index.html` (served with GitHub Pages)
- Android test APK: [Trekker.apk](https://github.com/trekker-app/trekker-app/releases/download/apk-latest/Trekker.apk), built by `.github/workflows/apk.yml`

## How changes reach users

1. `python3 tools/build.py APP.html ADMIN.html` writes the **test link** `staging/`:
   app https://trekker-app.github.io/trekker-app/staging/ · admin https://trekker-app.github.io/trekker-app/staging/admin/
   (the staging admin shows the real data but never saves anything; an orange label marks both pages).
2. Check it there. Every pull request and push runs the **Smoke test** workflow (`tools/smoke.js`).
3. GitHub → Actions → **Publish staging to live** → Run workflow. It smoke-tests staging, copies it to the live
   files (`index.html`, `admin/index.html`, `img/`) and rebuilds the APK.

## Safety net

- **Nightly backup** (`.github/workflows/backup.yml`, 3:00 AM Kuwait) saves the Supabase `docs` table to the
  `backups` branch, encrypted. Needs repo secrets `SUPABASE_SECRET_KEY` and `BACKUP_PASSWORD`.
- **History inside the database** (`tools/supabase-setup-4.sql`): the old copy of every admin document is kept
  (one per hour, 3 days). Put one back: `select public.tk_restore('pub/app', '2026-12-01 07:00+03');`
- **Usage numbers**: the live app counts place opens and «ذهاب للموقع» presses in table `events` (same SQL file).
