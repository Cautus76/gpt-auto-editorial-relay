"""Read one article folder from the filesystem or an rclone remote."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

from .package import read_limited

FILE_LIMIT = 8_000_000
IMAGE_SUFFIXES = {'.png', '.jpg', '.jpeg', '.webp'}
TEXT_SUFFIXES = {'.txt', '.md'}
FOLDER_NAME = re.compile(r'[A-Za-z0-9_-]{1,120}')


def article_files(names):
    texts = []
    images = []
    for name in names:
        path = PurePosixPath(name)
        if path.name != name or '\\' in name or name in ('.', '..'):
            raise ValueError('Unsafe input filename')
        if path.suffix.lower() in TEXT_SUFFIXES:
            texts.append(name)
        elif path.suffix.lower() in IMAGE_SUFFIXES:
            images.append(name)
    if not 1 <= len(texts) <= 30 or len(images) != 1:
        raise ValueError('Expected 1–30 text files and exactly one PNG, JPEG, or WebP')
    if len(set(texts + images)) != len(texts) + len(images):
        raise ValueError('Duplicate file names')
    return sorted(texts), images[0]


def check_total(texts):
    if any(not data for data in texts.values()) or sum(map(len, texts.values())) > FILE_LIMIT:
        raise ValueError('Text files must be nonempty and total at most 8 MB')


def local(folder):
    texts, cover = article_files(entry.name for entry in folder.iterdir() if entry.is_file())
    document = {name: read_limited(folder / name, FILE_LIMIT) for name in texts}
    check_total(document)
    return document, read_limited(folder / cover, FILE_LIMIT)


def remote(remote_root, day, article):
    daily = f'{remote_root.rstrip("/")}/{day}' if not remote_root.endswith(':') else remote_root + day
    if article is not None and not FOLDER_NAME.fullmatch(article):
        raise ValueError('Article folder names may contain ASCII letters, numbers, dashes, and underscores')

    def list_folder(path):
        result = subprocess.check_output(
            ['rclone', 'lsjson', path, '--max-depth', '1', '--retries', '1'], timeout=20
        )
        return json.loads(result)

    entries = list_folder(daily)
    folders = [entry['Name'] for entry in entries if entry['IsDir'] and FOLDER_NAME.fullmatch(entry['Name'])]
    if article is None and len(folders) > 1:
        raise ValueError('Multiple article folders found, specify --article')
    if article is not None and folders.count(article) != 1:
        raise ValueError('Expected exactly one folder with the requested name')
    path = daily
    if article or folders:
        path = f'{daily}/{article or folders[0]}'
        entries = list_folder(path)
    texts, cover = article_files(entry['Name'] for entry in entries if not entry['IsDir'])

    def get(name):
        data = subprocess.check_output(
            ['rclone', 'cat', f'{path}/{name}', '--count', str(FILE_LIMIT + 1), '--retries', '1'], timeout=30
        )
        if len(data) > FILE_LIMIT:
            raise ValueError(f'{name}: file too large')
        return data

    with ThreadPoolExecutor(max_workers=6) as pool:
        data = dict(zip(texts + [cover], pool.map(get, texts + [cover]), strict=True))
    image = data.pop(cover)
    check_total(data)
    return data, image
