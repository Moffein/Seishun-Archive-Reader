"""Check that every importer module and command works alone. Run python -B tests/fan_imports.py."""
import ast
from pathlib import Path
import subprocess
import sys
import unittest

IMPORT = Path(__file__).resolve().parents[1] / 'import'
PACKAGE = IMPORT / 'fan_translations'
COMMANDS = ('excel_replacement', 'msba', 'translation_packs', 'translation_source')
MODULES = COMMANDS + ('community_updates', 'decagrammaton', 'decagrammaton_alignment',
                      'decagrammaton_normalization', 'decagrammaton_references',
                      'fan_cache', 'fan_compiler', 'fan_diagnostics', 'fan_items', 'fan_labels',
                      'fan_momotalk', 'fan_names', 'fan_profiles', 'fan_students', 'fan_subtitles', 'scenario_matching', 'ui_keys')


def names(path):
    """Return the modules a file imports, including imports inside functions."""
    for node in ast.walk(ast.parse(path.read_text('utf8'))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = 'fan_translations.' * bool(node.level) + (node.module or '')
            yield base
            yield from (f'{base}.{alias.name}' for alias in node.names)


class Imports(unittest.TestCase):
    def run_python(self, *args):
        result = subprocess.run([sys.executable, '-B', *args], capture_output=True, text=True, cwd=IMPORT)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_modules_alone(self):
        # A cycle can stay hidden while another module happens to be loaded first.
        packaged = [f'fan_translations.{p.stem}' for p in PACKAGE.glob('*.py') if p.stem != '__init__']
        for name in (*MODULES, *packaged):
            with self.subTest(name):
                self.run_python('-c', f'import {name}')

    def test_commands(self):
        for name in COMMANDS:
            with self.subTest(name):
                self.run_python(name + '.py', '--help')

    def test_no_cycles(self):
        files = {p.stem: p for p in IMPORT.glob('*.py')}
        files |= {f'fan_translations.{p.stem}': p for p in PACKAGE.glob('*.py')}
        graph = {name: {n for n in names(path) if n in files} for name, path in files.items()}
        done = set()

        def visit(name, trail):
            self.assertNotIn(name, trail, ' -> '.join((*trail, name)))
            if name not in done:
                for other in graph[name]:
                    visit(other, (*trail, name))
                done.add(name)

        for name in graph:
            visit(name, ())

    def test_shared_code_knows_no_source_format(self):
        local = {p.stem for p in IMPORT.glob('*.py')} - {'flatbuffer'}
        for path in PACKAGE.glob('*.py'):
            self.assertFalse(local.intersection(names(path)), path.name)


if __name__ == '__main__':
    unittest.main()
