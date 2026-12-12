# Trekker backups

One file per night in db/ (all tables). Encrypted files (.enc) need BACKUP_PASSWORD:

    openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in FILE.json.gz.enc -out FILE.json.gz
    python3 tools/backup.py --show FILE.json.gz
    python3 tools/backup.py --export FILE.json.gz out/   # one JSON file per table
