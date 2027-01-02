"""Run the test suite with one command, from any folder.

python -B tests/run.py            quick tests, no game data or viewer build needed
python -B tests/run.py all        quick, viewer and library tests
python -B tests/run.py momotalk   tests whose name contains the word
python -B tests/run.py --list     every test, its group and what it needs

Exit codes: 0 everything selected passed, 1 a test failed, 2 a test could not run.
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent

# File names follow no convention, so every test is listed here. A file missing from
# these tables fails the run instead of being forgotten.
GROUPS = {
    'quick': (
        'band_stories.py',
        'community_updates_test.py', 'decagrammaton_import.py', 'english_profile_references.py', 'event_lobbies.py',
        'excel_replacement.py', 'fan_archives.py', 'fan_baseline_test.py', 'fan_compiling.py', 'fan_dialogs.py', 'fan_files.py',
        'fan_imports.py', 'fan_matching.py', 'fan_references.py', 'fan_students.py', 'fan_subtitles.py', 'frulink.py', 'import_diagnostics.py',
        'item_matching.py', 'label_matching.py', 'menu_music.py', 'momotalk_matching.py', 'msba_import.py', 'name_matching.py',
        'previews.py', 'profile_matching.py', 'scene_layers.py', 'scenario_matching.py', 'student_lines.py', 'student_voices.py',
        'students.py', 'test_flatbuffer.py', 'test_setup.py',
        'translation_source.py', 'translation_startup.py', 'ui_keys_matching.py', 'videos.py',
        'blinking.cjs', 'events.cjs', 'fan-fonts.cjs', 'fan-translations.cjs', 'idle-clips.cjs', 'lobby-lines.cjs', 'memo-motion.cjs', 'menu-music.cjs',
        'memo-translations.cjs', 'scene-videos.cjs', 'scene-sounds.cjs', 'settings.cjs', 'story-index.cjs', 'student-info.cjs', 'voice-recap.cjs',
        'web-scripts.cjs'),
    'viewer': ('fan_cache_safety.py', 'hosting.py', 'portable_server.py'),
    'library': ('fan_caption_timing.py', 'fan_alignment.py'),
}
BROWSER = 'Playwright and a running viewer with an imported library'
MANUAL = {
    'battles.cjs': BROWSER, 'continue.cjs': BROWSER, 'fan-switching.cjs': BROWSER, 'frulink.cjs': BROWSER, 'lobbies.cjs': BROWSER, 'localization.cjs': BROWSER, 'memos.cjs': BROWSER,
    'momotalk.cjs': BROWSER, 'quiz-retry.cjs': BROWSER, 'smoke.cjs': BROWSER, 'sprites.cjs': BROWSER,
    'student-popup.cjs': BROWSER, 'timing.cjs': BROWSER,
    'typography.cjs': BROWSER, 'videos.cjs': BROWSER,
    'compiler.cjs': 'two compiled Assets folders',
    'launcher.py': 'Linux with a terminal',
    'network.py': 'Linux with a network address',
    'verify.py': 'a complete Assets folder',
}
HELPERS = {'run.py', 'fan_baseline.py', 'browser.cjs', 'game_assets.py', 'table_rows.py'}
VIEWER = ('app/StoryViewer.dll',)
LIBRARY = VIEWER + ('.import/ScenarioScript.bin', 'Assets/library.json', 'Assets/scenes/1000006.json')
TIMEOUT = 170


def unlisted():
    known = {name for names in GROUPS.values() for name in names} | set(MANUAL) | HELPERS
    found = {path.name for path in TESTS.iterdir() if path.suffix in ('.py', '.cjs')}
    return sorted(found - known), sorted(known - found)


def environment():
    """Prefer the tools set up by install.bat or install.sh, like the viewer does."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
    rid = 'win-x64' if os.name == 'nt' else 'linux-x64'
    tools = [ROOT / '.tools' / ('dotnet-' + rid), ROOT / '.tools' / ('node-' + rid)]
    if os.name != 'nt':
        tools[1] /= 'bin'
    env['PATH'] = os.pathsep.join([str(p) for p in tools if p.is_dir()] + [env.get('PATH', '')])
    return env


def missing(name, group, env):
    """Return the first unmet prerequisite."""
    if name.endswith('.cjs') and not shutil.which('node', path=env['PATH']):
        return 'Node.js'
    if group == 'quick':
        return None
    if not shutil.which('dotnet', path=env['PATH']):
        return '.NET runtime'
    if name == 'fan_alignment.py' and not (ROOT / 'Assets/scenes/t10000.json').is_file():
        return 'Assets/scenes/t10000.json'
    for path in LIBRARY if group == 'library' else VIEWER:
        if not (ROOT / path).is_file():
            return path
    return None


def summary(output):
    """Report test counts, including tests that skipped themselves."""
    ran = re.search(r'^(?:Ran (\d+) tests?|(?:#|\u2139) tests (\d+))', output, re.M)
    skipped = re.search(r'(?:\bskipped=|^(?:#|\u2139) skipped )(\d+)', output, re.M)
    return int(ran[1] or ran[2]) if ran else None, int(skipped[1]) if skipped else 0


def run(name, group, env):
    path = TESTS / name
    env = dict(env)
    if group == 'viewer':
        # The default port may belong to a viewer that is already open.
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            env['VIEWER_PORT'] = str(sock.getsockname()[1])
    if path.suffix == '.cjs':
        command = [shutil.which('node', path=env['PATH']), str(path)]
    else:
        command = [sys.executable, '-B', str(path)]
    with tempfile.TemporaryDirectory(prefix='story-test-') as empty:
        # Python tests start in an empty folder, so one that quietly reads
        # installed game data fails here and not only on a clean checkout.
        work = empty if path.suffix == '.py' and group != 'library' else ROOT
        try:
            result = subprocess.run(command, cwd=work, env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=TIMEOUT)
        except subprocess.TimeoutExpired as error:
            return False, (error.stdout or b'').decode('utf8', 'replace') + f'\nStopped after {TIMEOUT} seconds'
    return result.returncode == 0, result.stdout.decode('utf8', 'replace')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('select', nargs='*', default=['quick'], help='quick, viewer, library, all or part of a name')
    parser.add_argument('--list', action='store_true', help='show every test without running it')
    parser.add_argument('--verbose', action='store_true', help='show the output of passing tests')
    args = parser.parse_args()
    # Test output can hold any script. A redirected Windows console cannot.
    sys.stdout.reconfigure(errors='replace')

    extra, absent = unlisted()
    for name in extra:
        print(f'FAIL {name}: add it to a group in tests/run.py')
    for name in absent:
        print(f'FAIL {name}: listed in tests/run.py but missing')
    broken = bool(extra or absent)
    env = environment()
    if args.list:
        for group, names in GROUPS.items():
            for name in names:
                need = missing(name, group, env)
                print(f'{group:8} {name}' + (f'  (missing {need})' if need else ''))
        for name, need in MANUAL.items():
            print(f'manual   {name}  (needs {need})')
        return int(broken)

    chosen = [(name, group) for group, names in GROUPS.items() for name in names
              if any(word in ('all', group) or (word not in GROUPS and word in name) for word in args.select)]
    if not chosen:
        parser.error('No test matches. Try --list. Manual tests are started directly.')
    failed, skipped, passed, cases, inner = [], [], 0, 0, 0
    for name, group in chosen:
        if name in absent:
            continue
        need = missing(name, group, env)
        if need:
            print(f'SKIP {name}: missing {need}')
            skipped.append(name)
            continue
        start = time.perf_counter()
        ok, output = run(name, group, env)
        count, skips = summary(output)
        ok = ok and count != 0
        detail = (f'{count} tests, ' if count is not None else '') + f'{time.perf_counter() - start:.1f} s'
        if skips:
            detail += f', {skips} skipped inside'
        print(f'{"ok  " if ok else "FAIL"} {name} ({detail})', flush=True)
        if not ok or args.verbose or skips:
            print('     ' + '\n     '.join(output.strip().splitlines()))
        cases += count or 0
        inner += skips
        if ok:
            passed += 1
        else:
            failed.append(name)
    print(f'\n{passed} files passed ({cases} counted tests), {len(failed)} failed, {len(skipped)} skipped')
    if failed:
        print('Failed: ' + ', '.join(failed))
    if skipped or inner:
        print('Not everything ran. Do not treat this as a full pass.')
    return 1 if failed or broken else 2 if skipped or inner else 0


if __name__ == '__main__':
    sys.exit(main())
