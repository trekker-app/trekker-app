#!/usr/bin/env python3
"""Build admin/inbox/trend-why.json from Trend Scout files (world-inbox/<Country>/*trends*.xlsx).
Public file: keeps only reason, publication name, date, source link; strips @handles and social links."""
import glob, json, re, sys, os
import openpyxl
INBOX = sys.argv[1] if len(sys.argv) > 1 else '/mnt/project-files/world-inbox/'
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), '..', 'admin', 'inbox', 'trend-why.json')
CC = {'turkey':'TR','türkiye':'TR','georgia':'GE','united kingdom':'GB','austria':'AT','netherlands':'NL','spain':'ES',
      'united states':'US','united states of america':'US','usa':'US','thailand':'TH','indonesia':'ID','sri lanka':'LK',
      'philippines':'PH','malaysia':'MY','egypt':'EG','morocco':'MA','azerbaijan':'AZ','switzerland':'CH','italy':'IT',
      'france':'FR','japan':'JP','saudi arabia':'SA','united arab emirates':'AE','uae':'AE','qatar':'QA','bahrain':'BH',
      'oman':'OM','kuwait':'KW','new zealand':'NZ','nicaragua':'NI'}
SOC = re.compile(r'tiktok|instagram|youtu|snapchat|(^|\.)x\.com|twitter|facebook|threads\.net|reddit', re.I)
items = {}
for f in sorted(glob.glob(os.path.join(INBOX, '*', '*trends*.xlsx'))):
    folder = os.path.basename(os.path.dirname(f))
    try:
        ws = openpyxl.load_workbook(f, read_only=True).worksheets[0]
        rows = list(ws.iter_rows(values_only=True))
    except Exception:
        continue
    h = [str(x or '').strip() for x in rows[0]]
    def col(n):
        return h.index(n) if n in h else -1
    ce, cc_, lc, ru = col('Place Name (English)'), col('Country'), col('Location Comments'), col('Tourism Reference URL')
    if ce < 0 or lc < 0:
        continue
    for r in rows[1:]:
        if not r or not r[ce]:
            continue
        en = str(r[ce]).strip()
        country = str((r[cc_] if cc_ >= 0 else '') or folder).strip().lower()
        cc = CC.get(country) or CC.get(folder.lower())
        txt = str(r[lc] or '')
        m = re.search(r'Trend:\s*([^·]+)', txt)
        if not m or not cc:
            continue
        why = m.group(1).strip()
        src = (re.search(r'Source:\s*([^·]+)', txt) or [None, ''])[1].strip()
        date = (re.search(r'Date:\s*(\d{4}-\d{2}-\d{2})', txt) or [None, ''])[1]
        url = str((r[ru] if ru >= 0 else '') or '').strip()
        social = bool(SOC.search(url) or SOC.search(src) or re.search(r'influencer|reel|tiktok', why, re.I))
        why = re.sub(r'@\w[\w.]*', '', why).strip()
        src = re.sub(r'@\w[\w.]*', '', src).strip(' ,;/')
        if SOC.search(url) or not url.startswith('https://'):
            url = ''
        upcoming = 'NOT YET OPEN' in txt
        items[(cc, en.lower())] = {'cc': cc, 'en': en, 'why': why, 'src': src, 'date': date, 'url': url,
                                  'kind': 'social' if social else 'article', **({'soon': 1} if upcoming else {})}
out = {'v': 1, 'items': sorted(items.values(), key=lambda x: (x['cc'], x['en']))}
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
with open(OUT, 'w', encoding='utf8') as fh:
    json.dump(out, fh, ensure_ascii=False, indent=0)
print(len(out['items']), 'trend reasons ->', OUT)
