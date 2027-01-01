"""Ask which languages of the videos to import."""
import re
import sys

# The name shown to the user, the name import/videos.py uses, and what else people type.
LANGUAGES = {
    'EN': ('en', 'english'),
    'JP': ('ja', 'japanese'),
    'KR': ('ko', 'korean'),
    'TH': ('th', 'thai'),
    'TW': ('zh-TW', 'chinese', 'zh'),
}
DEFAULT = ('EN', 'JP', 'KR')
NAMES = {alias.lower(): name for name, aliases in LANGUAGES.items() for alias in (name, *aliases)}


def parse(answer):
    words = [word for word in re.split(r'[\s,;+]+', answer.lower()) if word]
    if 'all' in words:
        return list(LANGUAGES)
    unknown = [word for word in words if word not in NAMES]
    if unknown:
        raise ValueError(f'Unknown video language: {", ".join(unknown)}. Choose from {", ".join(LANGUAGES)} or ALL.')
    return [name for name in LANGUAGES if name in {NAMES[word] for word in words}] or list(DEFAULT)


def choose(answer=None):
    """Return the chosen names. An answer from the command line is not asked for again."""
    if answer is None and sys.stdin.isatty():
        print('\nVideos are stored once per language, about 1.3 GiB each.\n'
              '  EN English   JP Japanese   KR Korean   TH Thai   TW Traditional Chinese\n'
              'The game has no Japanese subtitles. JP is the original voices with the English videos.', flush=True)
        while answer is None:
            answer = input('Languages to import (such as EN TH), ALL, or Enter for EN JP KR: ')
            try:
                parse(answer)
            except ValueError as error:
                print(error, flush=True)
                answer = None
    chosen = parse(answer or '')
    print('Video languages:', ', '.join(chosen), flush=True)
    return [LANGUAGES[name][0] for name in chosen]
