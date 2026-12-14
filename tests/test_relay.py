from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json

from editorial import compile, intake, package


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


class PackageTests(TestCase):
    def setUp(self):
        self.texts, self.cover = intake.local(EXAMPLES)
        self.article = compile.compile_texts(self.texts, self.cover)

    def test_stage_preserves_one_cover_and_is_repeatable(self):
        with TemporaryDirectory() as folder:
            staging = Path(folder)
            first = package.stage(self.article, self.cover, staging)
            self.assertEqual(package.stage(self.article, self.cover, staging), first)
            target = Path(first['path'])
            self.assertEqual((target / 'cover.png').read_bytes(), self.cover)
            self.assertEqual(json.loads((target / 'article.json').read_text()), self.article)
            self.assertEqual(set(self.article['editions']), {'en', 'fr'})
            self.assertIn('data-speaker-role="editor"', self.article['editions']['en']['body'])

    def test_required_languages_and_source_language(self):
        package.require_languages(self.article, ['en', 'fr'])
        with self.assertRaisesRegex(ValueError, 'Missing editions: pl'):
            package.require_languages(self.article, ['pl'])
        bad = deepcopy(self.article)
        bad['source_language'] = 'pl'
        with self.assertRaisesRegex(ValueError, 'source language'):
            package.validate(bad, self.cover)

    def test_rejects_changed_cover_or_injected_markup(self):
        with self.assertRaisesRegex(ValueError, 'image differs'):
            package.validate(self.article, self.cover + b'extra')
        bad = deepcopy(self.article)
        bad['editions']['fr']['body'] = '<p onclick="bad()">Changed</p>'
        with self.assertRaisesRegex(ValueError, 'unsupported_html_attribute'):
            package.validate(bad, self.cover)

    def test_combined_text(self):
        combined = b'\n'.join(self.texts.values())
        self.assertEqual(compile.compile_texts({'article.md': combined}, self.cover), self.article)

    def test_rclone_article_folder_selection(self):
        before = [{'Name': 'HARBOR', 'IsDir': True}, {'Name': 'SECOND', 'IsDir': True}]
        children = [{'Name': name, 'IsDir': False} for name in ['en.md', 'fr.md', 'cover.png']]

        def run(args, **kwargs):
            operation, target = args[1:3]
            if operation == 'lsjson':
                return json.dumps(children if target.endswith('/HARBOR') else before).encode()
            name = target.split('/')[-1]
            return self.cover if name == 'cover.png' else self.texts[name]

        with patch('editorial.intake.subprocess.check_output', side_effect=run):
            with self.assertRaisesRegex(ValueError, 'Multiple article folders'):
                intake.remote('drive:Editorial', '2026-01-15', None)
            files, cover = intake.remote('drive:Editorial', '2026-01-15', 'HARBOR')
        self.assertEqual(files, self.texts)
        self.assertEqual(cover, self.cover)
