"""CLI for preparing and validating publication packages."""
import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import subprocess

from PIL import Image

from . import compile, intake, package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    local = commands.add_parser('compile', help='compile a local article folder')
    local.add_argument('folder', type=Path)
    drive = commands.add_parser('drive', help='compile a dated folder from a configured rclone remote')
    drive.add_argument('remote', help='rclone remote and optional root, e.g. mydrive:Editorial')
    drive.add_argument('--date', type=date.fromisoformat, default=datetime.now(timezone.utc).date())
    drive.add_argument('--article', help='exact article subfolder name')
    for command in (local, drive):
        command.add_argument('--output', type=Path, default=package.STAGING)
    validate = commands.add_parser('validate', help='check existing JSON and its cover')
    validate.add_argument('article', type=Path)
    validate.add_argument('cover', type=Path)
    for command in (local, drive, validate):
        command.add_argument('--require-language', action='append', default=[])
    args = parser.parse_args()
    try:
        if args.command == 'validate':
            article = json.loads(
                package.read_limited(args.article, intake.FILE_LIMIT).decode('utf-8'),
                object_pairs_hook=package.unique_object, parse_constant=package.nonfinite,
            )
            cover = package.read_limited(args.cover, intake.FILE_LIMIT)
            package.validate(article, cover)
            package.require_languages(article, args.require_language)
            result = {'status': 'validated', 'revision': package.digest(article), 'edition_count': len(article['editions'])}
        else:
            if args.command == 'compile':
                texts, cover = intake.local(args.folder)
            else:
                texts, cover = intake.remote(args.remote, args.date.isoformat(), args.article)
            article = compile.compile_texts(texts, cover)
            package.require_languages(article, args.require_language)
            result = package.stage(article, cover, args.output)
    except (ValueError, OSError, SyntaxError, subprocess.SubprocessError, Image.DecompressionBombError) as error:
        parser.exit(2, f'{error}\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
