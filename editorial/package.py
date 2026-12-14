"""Validate and stage immutable article packages with one original cover."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator
from lxml import html
from PIL import Image

from . import checks

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / 'schemas/article-package.schema.json'
STAGING = Path('dist')


def digest(package):
    encoded = json.dumps(package, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return sha256(encoded).hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON key: {key}')
        result[key] = value
    return result


def nonfinite(value):
    raise ValueError(f'Unsupported JSON number: {value}')


def read_limited(path, limit):
    with path.open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f'{path.name}: file too large')
    return raw


def validate(package, cover):
    schema = json.loads(SCHEMA.read_text(encoding='utf-8'))
    issues = sorted(Draft202012Validator(schema).iter_errors(package), key=lambda error: error.json_path)
    if issues:
        raise ValueError('\n'.join(f'{error.json_path}: {error.message}' for error in issues))
    if type(package['schema_version']) is not int:
        raise ValueError('schema_version: integer required')
    if package['primary_topic'] in package['secondary_topics']:
        raise ValueError('secondary_topics: repeats primary topic')
    if sha256(cover).hexdigest() != package['cover']['sha256']:
        raise ValueError('cover.sha256: image differs from the declared file')
    with Image.open(BytesIO(cover)) as image:
        if image.format not in {'PNG', 'JPEG', 'WEBP'} or image.width * image.height > 25_000_000 or image.is_animated:
            raise ValueError('cover: a single PNG, JPEG or WebP of up to 25 megapixels is required')
        image.verify()

    source_language = package['source_language']
    if source_language not in package['editions']:
        raise ValueError('The source language must have its own edition')
    source_edition = package['editions'][source_language]
    for language, edition in package['editions'].items():
        try:
            checks.validate_content(edition)
            for name in ('title', 'perex', 'alt_text', 'illustration_caption'):
                if '<' in edition[name] or '\n' in edition[name] or '\r' in edition[name]:
                    raise ValueError(f'{name}: plain text on one line required')
            if not edition['alt_text'].strip():
                raise ValueError('alt_text: required')
            for source in edition['sources']:
                link = urlsplit(source['url'] or '')
                if (source['verification'] == 'no_external_sources') != (source['url'] is None):
                    raise ValueError('sources: verification does not match the URL')
                if not source['title'].strip() or (source['url'] and (
                    not link.hostname or link.username or any(ch.isspace() for ch in source['url'])
                )):
                    raise ValueError('sources: invalid label or URL')
            if [(s['url'], s['verification']) for s in edition['sources']] != [
                (s['url'], s['verification']) for s in source_edition['sources']
            ]:
                raise ValueError('sources: URL or verification differs from the source edition')
            checks.check_body(edition['body'], source_edition['body'])
            root = html.fragment_fromstring(edition['body'], create_parent=True)
            plain = ' '.join(root.text_content().split())
            if not plain or plain in (edition['title'].strip(), edition['perex'].strip()):
                raise ValueError('body: full article required')
            if root.xpath('.//img'):
                raise ValueError('body: place the shared cover in the cover field')
        except ValueError as error:
            raise ValueError(f'editions.{language}: {error}') from error


def require_languages(package, languages):
    missing = set(languages) - package['editions'].keys()
    if missing:
        raise ValueError('Missing editions: ' + ', '.join(sorted(missing)))


def stage(package, cover, staging=STAGING):
    validate(package, cover)
    revision = digest(package)
    staging.mkdir(parents=True, mode=0o700, exist_ok=True)
    target = staging / revision
    with Image.open(BytesIO(cover)) as image:
        extension = {'PNG': '.png', 'JPEG': '.jpg', 'WEBP': '.webp'}[image.format]
    cover_name = 'cover' + extension
    with tempfile.TemporaryDirectory(prefix='.draft-', dir=staging) as directory:
        temporary = Path(directory)
        (temporary / 'article.json').write_text(json.dumps(package, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        (temporary / cover_name).write_bytes(cover)
        try:
            temporary.rename(target)
        except OSError:
            if not target.is_dir():
                raise
            if (json.loads((target / 'article.json').read_text()) != package or
                (target / cover_name).read_bytes() != cover):
                raise ValueError('Existing draft revision contains different data') from None
    return {'status': 'ready', 'revision': revision, 'edition_count': len(package['editions']),
            'path': str(target)}
