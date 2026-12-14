"""Structural checks for HTML rendered from editorial text."""
from collections import Counter
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit

TAGS = frozenset('p h2 h3 h4 strong em ul ol li blockquote table thead tbody tr th td code pre a br hr span b i div'.split())
VOID = {'br', 'hr'}


class PassError(ValueError):
    pass


class BodyCheck(HTMLParser):
    def __init__(self, value):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.elements = Counter()
        self.links = Counter()
        self.feed(value)
        self.close()
        if self.stack:
            raise PassError('unclosed_html_elements')

    def handle_starttag(self, tag, attrs):
        if tag not in TAGS:
            raise PassError('unsupported_html_element')
        keys = [name for name, _ in attrs]
        if len(set(keys)) != len(keys):
            raise PassError('duplicate_html_attribute')
        attrs = dict(attrs)
        allowed = {'a': {'href'}, 'p': {'data-speaker-role'},
                   'span': {'dir'}, 'td': {'colspan', 'rowspan'}, 'th': {'colspan', 'rowspan'},
                   'div': {'data-article-section'}, 'h2': {'data-article-section'}, 'h3': {'data-article-section'}}.get(tag, set())
        if set(attrs) - allowed:
            raise PassError('unsupported_html_attribute')
        if 'data-article-section' in attrs and attrs['data-article-section'] not in ('editorial-note', 'sources', 'interview-details'):
            raise PassError('unsupported_article_section')
        if tag == 'a':
            href = attrs.get('href') or ''
            parts = urlsplit(href)
            if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username:
                raise PassError('invalid_source_link')
            self.links[href] += 1
        if tag not in VOID:
            self.stack.append(tag)
        self.elements[tag] += 1
        if attrs.get('data-speaker-role') == 'editor':
            self.elements['editor'] += 1

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            raise PassError('unbalanced_html_elements')


def check_body(body, reference):
    current = BodyCheck(body)
    prior = BodyCheck(reference)
    for key in ('table', 'tr', 'td', 'th', 'editor'):
        if current.elements[key] != prior.elements[key]:
            raise PassError(f'Article structure differs for {key}')
    if current.links != prior.links:
        raise PassError('Article links differ from the source edition')


def validate_content(data):
    limits = {'title': 220, 'perex': 4000, 'alt_text': 1000, 'illustration_caption': 1000}
    too_long = [field for field, limit in limits.items() if len(data.get(field, '')) > limit]
    if too_long or len(', '.join(data['keywords'])) > 320:
        raise PassError('article_field_too_long')
    for field in ('title', 'perex', 'body'):
        if not data[field].strip():
            raise PassError('missing_article_content')
    if not data['sources'] or any(len(s['title']) > 255 or len(s['url'] or '') > 500 for s in data['sources']):
        raise PassError('article_source_fields_invalid')
    for field in ('hashtags', 'keywords'):
        items = [item.strip().casefold() for item in data[field]]
        if len(items) != 5 or len(set(items)) != 5 or not all(items):
            raise PassError('incorrect_article_tags')
    if any(not re.fullmatch(r'#[\w]+', tag) for tag in data['hashtags']):
        raise PassError('incorrect_article_hashtags')
