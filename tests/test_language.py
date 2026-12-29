"""Folder names are presentation, not database keys. No real files are moved."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.core import planner, rules, language


class FolderNames(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def plan(self, ext, **kwargs):
        name = 'report.' + ext
        file = dict(path=str(self.root / name), name=name, ext=ext, size=1)
        return planner.build_plan([file], str(self.root), rules=rules.BUILTIN_RULES,
                                  by_year_images=True, **kwargs)[0]

    def test_all_rules(self):
        for lang in ['ru', 'en', 'zh-CN']:
            for ext in rules.BUILTIN_RULES:
                row = self.plan(ext, lang=lang)
                self.assertNotRegex(str(Path(row['dst']).relative_to(self.root)), r'[一-鿿]')
                self.assertEqual(row['category'], rules.BUILTIN_RULES[ext][0])

    def test_persisted_and_explicit_locale(self):
        with patch.object(language.db, 'get_setting', return_value='ru'):
            self.assertEqual(Path(self.plan('txt')['dst']), self.root / 'Документы/Тексты/report.txt')
            self.assertEqual(Path(self.plan('txt', lang='en')['dst']), self.root / 'Documents/Text/report.txt')
            self.assertEqual(Path(self.plan('png')['dst']), self.root / 'Изображения/Год неизвестен/report.png')
        self.assertEqual(Path(self.plan('zzz', lang='zh-CN')['dst']), self.root / 'Other/report.zzz')

    def test_literal_and_overrides(self):
        override = {str(self.root / 'report.txt'): ('文档', 'Custom')}
        self.assertEqual(Path(self.plan('txt', lang='ru', category_map=override)['dst']),
                         self.root / 'Документы/Custom/report.txt')
        self.assertEqual(Path(self.plan('txt', category_map=override, literal_paths=True)['dst']),
                         self.root / '文档/Custom/report.txt')

    def test_weekly_report(self):
        from backend.core.report import export_html
        for lang, name in [('ru', 'Документы'), ('en', 'Documents')]:
            with patch.object(language.db, 'get_setting', return_value=lang):
                page = export_html({'new_sample': [{'name': '<sample>', 'category': '文档'}]})
                self.assertIn(name, page)
                self.assertIn('&lt;sample&gt;', page)
                self.assertNotRegex(page, r'[一-鿿]')

    def test_equal_size_is_not_identity(self):
        dst = self.root / 'Documents/Text/report.txt'
        dst.parent.mkdir(parents=True)
        dst.write_bytes(b'a')
        row = self.plan('txt', lang='en', skip_equal_size=False)
        self.assertEqual(Path(row['dst']), dst.with_name('report (1).txt'))
        self.assertEqual(row['action'], 'move')
        self.assertEqual(dst.read_bytes(), b'a')


if __name__ == '__main__':
    unittest.main()
