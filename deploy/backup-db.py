#!/usr/bin/env python3
"""Point-in-time backup of the Algo-T SQLite database.

Uses sqlite3's online backup API rather than copying the file: that takes a
consistent snapshot while the app is mid-write, which a plain `cp` does not.
The snapshot is integrity-checked before it replaces anything, then gzipped.

Run it by hand:

    python3 deploy/backup-db.py

Restore the most recent backup (stop the app first so nothing is writing):

    pm2 stop algo-t
    gunzip -c /var/backups/algo-t/algo_trading-YYYYmmdd-HHMMSS.db.gz \\
        > /var/www/Algo-t/instance/algo_trading.db
    pm2 start algo-t

Cron runs this every 3 hours; see `crontab -l`.
"""
import gzip
import os
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone

DB_PATH = os.environ.get('ALGOT_DB', '/var/www/Algo-t/instance/algo_trading.db')
BACKUP_DIR = os.environ.get('ALGOT_BACKUP_DIR', '/var/backups/algo-t')

# Keep a month of history, but never prune below MIN_KEEP however old they are —
# a month of downtime shouldn't leave us with zero backups.
RETENTION_DAYS = 30
MIN_KEEP = 12


def log(msg: str) -> None:
    print(f'{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} backup-db: {msg}', flush=True)


def snapshot(src: str, dest_fd: str) -> None:
    """Consistent copy of a live database via the online backup API."""
    src_conn = sqlite3.connect(f'file:{src}?mode=ro', uri=True)
    try:
        dst_conn = sqlite3.connect(dest_fd)
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    finally:
        src_conn.close()


def verify(path: str) -> None:
    conn = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
    try:
        result = conn.execute('PRAGMA integrity_check').fetchone()[0]
        if result != 'ok':
            raise RuntimeError(f'integrity check failed: {result}')
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        missing = {'trades', 'daily_stats', 'signals'} - tables
        if missing:
            # Refusing here is the whole point: this is exactly the state the
            # database was left in when the test suite dropped its tables, and
            # a backup of an empty schema would silently paper over it.
            raise RuntimeError(f'expected tables missing: {sorted(missing)}')
        counts = {t: conn.execute(f'SELECT count(*) FROM {t}').fetchone()[0]
                  for t in sorted(tables)}
        log('verified ok — ' + ', '.join(f'{t}={n}' for t, n in counts.items()))
    finally:
        conn.close()


def prune() -> None:
    backups = sorted(
        (f for f in os.listdir(BACKUP_DIR) if f.endswith('.db.gz')),
        reverse=True,
    )
    cutoff = datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)
    for stale in backups[MIN_KEEP:]:
        path = os.path.join(BACKUP_DIR, stale)
        if datetime.fromtimestamp(os.path.getmtime(path), timezone.utc) < cutoff:
            os.remove(path)
            log(f'pruned {stale}')


def main() -> int:
    if not os.path.exists(DB_PATH):
        log(f'ERROR: no database at {DB_PATH}')
        return 1

    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    final = os.path.join(BACKUP_DIR, f'algo_trading-{stamp}.db.gz')

    tmp_dir = tempfile.mkdtemp(prefix='algot-backup-', dir=BACKUP_DIR)
    try:
        raw = os.path.join(tmp_dir, 'snapshot.db')
        snapshot(DB_PATH, raw)
        verify(raw)

        # Compress into place only after the snapshot has been vouched for.
        with open(raw, 'rb') as fsrc, gzip.open(final + '.part', 'wb') as fdst:
            shutil.copyfileobj(fsrc, fdst)
        os.replace(final + '.part', final)
    except Exception as exc:  # noqa: BLE001 - cron wants the reason on stdout
        log(f'ERROR: {exc}')
        return 1
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    log(f'wrote {final} ({os.path.getsize(final) / 1024:.1f} KB)')
    prune()
    return 0


if __name__ == '__main__':
    sys.exit(main())
