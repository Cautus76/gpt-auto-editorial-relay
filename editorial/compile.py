"""Compile one or more UTF-8 editorial texts into an article package."""
from hashlib import sha256
from pathlib import PurePosixPath
import re

from lxml import html
from markdown_it import MarkdownIt

LANGUAGE = r'[a-z]{2,3}(?:-[a-z0-9]{2,8})*'
SECTION = re.compile(rf'^## ({LANGUAGE})[ \t]*$', re.MULTILINE)
LABELS = {
    'Title': 'title',
    'Summary': 'perex',
    'Hashtags': 'hashtags',
    'Keywords': 'keywords',
    'Alt text': 'alt_text',
    'Caption': 'illustration_caption',
}
HEADER = {'Source ID', 'Source language', 'Type', 'Primary topic', 'Secondary topics', 'Source'}
MARKDOWN = MarkdownIt('commonmark', {'html': False}).enable('table')


def decode(raw):
    return raw.decode('utf-8-sig').replace('\r\n', '\n').replace('\r', '\n')


def metadata(text, allowed):
    fields = {}
    sources = []
    for line in text.splitlines():
        if not line.strip():
            continue
        key, separator, value = line.partition(':')
        value = value.strip()
        if not separator or key not in allowed or key in fields:
            raise ValueError('Unknown or repeated metadata field')
        if key == 'Source':
            title, pipe, url = value.rpartition('|')
            title, url = title.strip(), url.strip()
            if not pipe or not title:
                raise ValueError('Source must have the form "label | URL"')
            sources.append({'title': title, 'url': url or None,
                            'verification': 'provided' if url else 'no_external_sources'})
        else:
            fields[key] = value
    return fields, sources


def render(markdown, note):
    root = html.fragment_fromstring(MARKDOWN.render(markdown), create_parent=True)
    for cell in root.xpath('.//th | .//td'):
        cell.attrib.pop('style', None)
    for paragraph in root.xpath('./p'):
        lead = paragraph[0] if len(paragraph) and not paragraph.text and paragraph[0].tag == 'strong' else None
        text = (lead.text if lead is not None else paragraph.text) or ''
        if not text.startswith('Editor:'):
            continue
        paragraph.set('data-speaker-role', 'editor')
        if lead is None:
            paragraph.text = None
            lead = html.Element('strong')
            paragraph.insert(0, lead)
        lead.text = 'Editor:'
        lead.tail = text[len('Editor:'):] + (lead.tail or '')
    if note:
        wrapper = html.Element('div', {'data-article-section': 'editorial-note'})
        paragraph = html.Element('p')
        paragraph.text = note
        wrapper.append(paragraph)
        root.append(wrapper)
    return '\n'.join(html.tostring(child, encoding='unicode', with_tail=False) for child in root)


def split_files(texts):
    if len(texts) == 1:
        return decode(next(iter(texts.values())))
    editions = {}
    header = None
    for name, raw in texts.items():
        language = PurePosixPath(name).stem
        if not re.fullmatch(LANGUAGE, language) or language in editions:
            raise ValueError('Name separate files by language code, such as en.md and pl.md')
        content = decode(raw)
        parts = SECTION.split(content)
        if len(parts) != 3 or parts[1] != language:
            raise ValueError(f'{name} must contain one matching language section')
        if parts[0].strip():
            if header is not None:
                raise ValueError('Only the source-language file may contain the shared header')
            fields, _ = metadata(parts[0], HEADER)
            if fields.get('Source language') != language:
                raise ValueError('The shared header belongs in the source-language file')
            header = parts[0]
        editions[language] = f'## {language}\n{parts[2]}'
    if header is None:
        raise ValueError('The shared header is missing')
    return header + '\n' + '\n'.join(editions.values())


def compile_texts(texts, cover):
    parts = SECTION.split(split_files(texts))
    if len(parts) < 3:
        raise ValueError('Expected a language section such as ## en')
    header, shared_sources = metadata(parts[0], HEADER)
    missing = [key for key in ('Source ID', 'Source language', 'Type', 'Primary topic') if not header.get(key)]
    if missing:
        raise ValueError('Missing shared fields: ' + ', '.join(missing))
    editions = {}
    for language, block in zip(parts[1::2], parts[2::2], strict=True):
        if language in editions:
            raise ValueError(f'Duplicate edition: {language}')
        marker = re.search(r'^Body:[ \t]*$', block, re.MULTILINE)
        if not marker:
            raise ValueError(f'{language}: missing Body: on its own line')
        fields, sources = metadata(block[:marker.start()], {*LABELS, 'Editorial note', 'Source'})
        missing = [label for label in LABELS if label not in fields]
        if missing:
            raise ValueError(f'{language}: missing ' + ', '.join(missing))
        body = render(block[marker.end():], fields.get('Editorial note'))
        edition = {field: fields[label] for label, field in LABELS.items()}
        edition['hashtags'] = edition['hashtags'].replace(',', ' ').split()
        edition['keywords'] = [word.strip() for word in edition['keywords'].split(',')]
        editions[language] = {**edition, 'body': body, 'sources': sources or shared_sources}
    return {
        'schema_version': 1,
        'source_id': header['Source ID'],
        'source_language': header['Source language'],
        'article_type': header['Type'],
        'primary_topic': header['Primary topic'],
        'secondary_topics': [topic.strip() for topic in header.get('Secondary topics', '').split(',') if topic.strip()],
        'cover': {'sha256': sha256(cover).hexdigest()},
        'editions': editions,
    }
