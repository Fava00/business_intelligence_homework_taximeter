"""Back up Metabase or restore a backup into a new database, optionally activating it."""
import argparse
import os
import subprocess
import sys
import uuid
from pathlib import Path

from metabase_dashboard import ROOT, settings


def docker(*args, **kwargs):
    return subprocess.run(['docker', 'compose', *args], cwd=ROOT, check=True, **kwargs)


def pg(user, program, *args, **kwargs):
    return docker('exec', '-T', 'postgres', program, '-U', user, *args, **kwargs)


def backup(user, path):
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(f'Refusing to overwrite existing backup: {path}')
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temporary.open('xb') as output:
            pg(user, 'pg_dump', '-Fc', 'metabase', stdout=output)
        if not temporary.stat().st_size:
            raise RuntimeError('Backup file is empty')
        temporary.rename(path)
    finally:
        temporary.unlink(missing_ok=True)
    print(f'Metabase backup created: {path}')


def rename_db(user, source, target):
    pg(user, 'psql', '-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-c', f'ALTER DATABASE "{source}" RENAME TO "{target}"')


def restore(user, path, activate):
    path = path.resolve(strict=True)
    suffix = uuid.uuid4().hex[:12]
    staged = 'mb_restore_' + suffix
    previous = 'mb_previous_' + suffix
    pg(user, 'createdb', staged)
    print(f'Restoring into isolated database {staged}', flush=True)
    try:
        with path.open('rb') as source:
            pg(user, 'pg_restore', '--exit-on-error', '--no-owner', '-d', staged, stdin=source)
        check = pg(user, 'psql', '-d', staged, '-v', 'ON_ERROR_STOP=1', '-tA', '-c',
                   "SELECT count(*) FROM report_dashboard WHERE archived=false", capture_output=True, text=True).stdout.strip()
        print(f'Staged restore contains {check} active dashboard(s).', flush=True)
    except Exception:
        print(f'Restore failed; live Metabase is unchanged. The staged database {staged} has been retained for inspection.', file=sys.stderr)
        raise
    if not activate:
        print(f'Staged database retained: {staged}. Live Metabase was not changed.')
        return

    print('Stopping Metabase before switching databases.', flush=True)
    docker('stop', 'metabase')
    old_renamed = False
    try:
        rename_db(user, 'metabase', previous)
        old_renamed = True
        rename_db(user, staged, 'metabase')
    except Exception:
        if old_renamed:
            try:
                rename_db(user, previous, 'metabase')
            except Exception:
                print(f'ROLLBACK FAILED: restore database {previous} to the name metabase before restarting the service.', file=sys.stderr)
                raise
        docker('start', 'metabase')
        raise
    docker('start', 'metabase')
    print(f'Restored Metabase activated. The previous database was retained as {previous}.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('backup', 'restore'))
    parser.add_argument('path', type=Path, help='Custom-format dump file')
    parser.add_argument('--activate', action='store_true', help='For restore: switch the live Metabase to the restored database')
    args = parser.parse_args()
    if args.activate and args.action != 'restore':
        parser.error('--activate is only valid with restore')
    user = settings().get('POSTGRES_USER', 'taximeter')
    if args.action == 'backup':
        backup(user, args.path)
    else:
        restore(user, args.path, args.activate)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f'Error: {error}', file=sys.stderr)
        raise SystemExit(1)
