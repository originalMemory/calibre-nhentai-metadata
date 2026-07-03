import importlib.util
import sys
import types
import unittest
from pathlib import Path


def load_plugin():
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root))

    calibre = types.ModuleType('calibre')
    calibre._ = lambda text: text
    sys.modules['calibre'] = calibre

    metadata_base = types.ModuleType('calibre.ebooks.metadata.book.base')
    metadata_base.Metadata = type('Metadata', (), {})
    sys.modules['calibre.ebooks.metadata.book.base'] = metadata_base

    source_base = types.ModuleType('calibre.ebooks.metadata.sources.base')
    source_base.Source = type('Source', (), {'__init__': lambda self, *args, **kwargs: None})
    source_base.Option = lambda *args, **kwargs: args
    sys.modules['calibre.ebooks.metadata.sources.base'] = source_base

    spec = importlib.util.spec_from_file_location('nhentai_plugin', root / '__init__.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SearchQueryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plugin = load_plugin()

    def test_clean_search_query_strips_spaces_and_configured_terms(self):
        query = self.plugin.clean_search_query('  Test Book 黑白版  ', '黑白版, ,全彩版')

        self.assertEqual(query, 'Test Book')

    def test_clean_search_query_falls_back_when_terms_remove_everything(self):
        query = self.plugin.clean_search_query('  黑白版  ', '黑白版')

        self.assertEqual(query, '黑白版')


if __name__ == '__main__':
    unittest.main()
