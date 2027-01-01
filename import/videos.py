"""Copy the game's story films, Main Story recaps and promotional videos, and describe them for the viewer.

video/index.json: every story film by ID and by file name, as [picture, sound], in English if imported.
video/gallery.json: the same films in the chosen languages and with Korean voices, which scenes play them, the
promotional videos, and the recaps. The viewer does not show the recaps yet.

--languages limits the import. Japanese stands for the original voices, which are always imported.
"""
import argparse
import json
import re
import shutil

import sqlcipher3

from extract import root, out, database
from flatbuffer import FlatRow

# Column of each text language in the Video_Global tables. There are no Japanese pictures.
LANGUAGES = {'en': 8, 'ko': 2, 'th': 4, 'zh-TW': 6}
# The promotional videos mark English with a v.
MARKS = {'en': 'v', 'ko': 'kr', 'th': 'th', 'zh-TW': 'tw'}
# Column of each language's title in LocalizeEtc. The description follows it.
TITLES = {'ko': 2, 'ja': 4, 'th': 6, 'zh-TW': 8, 'en': 10}


def leaf(path):
    return path.split('/')[-1].lower()


class Library:
    """Files are found first and copied together, so that the space they need is known."""
    def __init__(self):
        media = [path for pattern in ('Scenario/*/*', 'Cafe/PV/*', 'Video/Main_Digest*', 'Audio/Videos/Main_Digest*')
                 for path in root.glob('*/MediaResources/' + pattern) if path.is_file()]
        self.paths = {path.stem.lower(): path for path in media}
        self.found = {}

    def find(self, *names):
        for name in names:
            if path := self.paths.get(name):
                self.found[path.name.lower()] = path
                return path.name.lower()
        return ''

    def copy(self, folder, names):
        folder.mkdir(parents=True, exist_ok=True)
        missing = {}
        for name in sorted(names):
            path = self.found[name]
            target = folder / name
            if not target.is_file() or target.stat().st_size != path.stat().st_size:
                missing[target] = path
        size = sum(path.stat().st_size for path in missing.values())
        if shutil.disk_usage(folder).free < size + 2**28:
            raise OSError(f'The videos need {size / 2**30:.1f} GiB of free space.')
        print(f'Copying {len(missing)} video files, {size / 2**30:.1f} GiB', flush=True)
        for target, path in missing.items():
            # An interrupted copy must not pass for a finished one.
            partial = target.with_name(target.name + '.part')
            shutil.copyfile(path, partial)
            partial.replace(target)

    def remove_others(self, folder, names):
        """Delete languages that are no longer wanted. Only files that the game still has, so they can come back."""
        others = {path.name.lower() for path in self.paths.values()} - names
        removed = [path for path in folder.iterdir() if path.name in others]
        for path in removed:
            path.unlink()
        if removed:
            print(f'Removed {len(removed)} video files in other languages', flush=True)


def keep_languages(films, languages):
    """Drop what was not chosen. English stays wherever a chosen language has no picture of its own."""
    wanted = {'en' if language == 'ja' else language for language in languages}
    for entry in films:
        if 'ko' not in wanted:
            entry.pop('korean', None)
        for version in filter(None, (entry, entry.get('korean'))):
            video = version['video']
            kept = {language: name for language, name in video.items() if language in wanted}
            if wanted - video.keys() and 'en' in video:
                kept['en'] = video['en']
            version['video'] = kept or video


def files(films):
    versions = [version for entry in films for version in (entry, entry.get('korean')) if version]
    return {name for version in versions for name in (version['sound'], *version['video'].values()) if name}


def pictures(library, base, row, english_only=False):
    """The picture in each language that has its own. All others use English."""
    names = {language: leaf(row.text(column)) for language, column in LANGUAGES.items()} if row else {}
    english = library.find(names.get('en'), base + '_en', base)
    result = {'en': english} if english else {}
    if english_only:
        return result
    for language, name in names.items():
        picture = library.find(name)
        if picture and picture != english:
            result[language] = picture
    return result


def film(library, number, row, japanese, korean, intro):
    """One row of the Video table. Its second picture and sound, if any, are for Korean voices."""
    bases, sounds = [leaf(path) for path in row.texts(3)], [leaf(path) for path in row.texts(5)]
    video = pictures(library, bases[0], japanese.get(number), intro)
    if not video:
        return None
    result = {'video': video, 'sound': library.find(*sounds[:1], bases[0].replace('_video', '_sound'))}
    dubbed = library.find(*sounds[1:2])
    if dubbed:
        result['korean'] = {'video': pictures(library, bases[-1], korean.get(number)) or video, 'sound': dubbed}
    return result


def promotions(library):
    """Found by file name: the tables of some game versions lack the newest one, or name files that do not exist."""
    found = {}
    for name in library.paths:
        if match := re.fullmatch(r'(pv_(\d+)(_ep)?)_video(?:-(?:kr|th|tw|v))?', name):
            found[int(match[2]), bool(match[3])] = match[1]
    films, listed = {}, []
    for (number, extra), key in sorted(found.items()):
        video = {}
        for language, mark in MARKS.items():
            if picture := library.find(f'{key}_video-{mark}', *([f'{key}_video'] if language == 'en' else [])):
                video[language] = picture
        if 'en' not in video:
            continue
        films[key] = {'video': video, 'sound': library.find(key + '_sound')}
        if dubbed := library.find(key + '_sound_kr'):
            films[key]['korean'] = {'video': video, 'sound': dubbed}
        ending = 'th' if extra or number % 100 in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(number % 10, 'th')
        # As the game writes it, in every language.
        listed.append({'film': key, 'title': f"{number}{'.5' * extra}{ending} PV"})
    return films, listed


def recaps(db, films):
    """The game's list of Main Story recaps, in its order. The names are those of the volumes."""
    result = []
    try:
        rows = [FlatRow(data) for data, in db.execute('SELECT Bytes FROM ScenarioModeDigestDBSchema ORDER BY rowid')]
    except sqlcipher3.OperationalError as error:  # Game versions without recaps.
        print('No Main Story recaps:', error)
        return result
    texts = {row.uint32(6): None for row in rows}
    for data, in db.execute('SELECT Bytes FROM LocalizeEtcDBSchema'):
        text = FlatRow(data)
        if text.uint32(1) in texts:
            texts[text.uint32(1)] = text
    for row in rows:
        if str(row.int32(5)) not in films:
            continue
        text = texts[row.uint32(6)]
        result.append({
            'film': str(row.int32(5)), 'order': row.int32(3), 'cover': leaf(row.text(4)) + '.webp',
            'title': {language: text.text(column) for language, column in TITLES.items()} if text else {},
            'description': {language: text.text(column + 1) for language, column in TITLES.items()} if text else {},
        })
    return sorted(result, key=lambda recap: recap['order'])


def scenes(db, films):
    """Which scene plays which film, in script order. Scenes outside the library are left to the viewer."""
    result = []
    for data, in db.execute('SELECT Bytes FROM ScenarioScriptDBSchema ORDER BY rowid'):
        if b'#video' not in data.lower():
            continue
        row = FlatRow(data)
        for line in row.text(9).splitlines():
            command, _, rest = line.strip().partition(';')
            number = rest.split(';')[0].strip()
            entry = [row.int64(1), number]
            if command.strip().lower() in ('#video', '#videons', '#videons2') and number in films and entry not in result:
                result.append(entry)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--languages', nargs='+', choices=['ja', *LANGUAGES], default=['ja', *LANGUAGES])
    languages = parser.parse_args().languages
    db = database()
    library = Library()
    japanese = {number: FlatRow(data) for number, data in db.execute('SELECT * FROM Video_Global_JPDBSchema')}
    try:
        korean = {number: FlatRow(data) for number, data in db.execute('SELECT * FROM Video_Global_KRDBSchema')}
    except sqlcipher3.OperationalError:  # Game versions without Korean pictures.
        korean = {}
    stories, films = {}, {}
    for number, data in db.execute('SELECT * FROM VideoDBSchema'):
        row = FlatRow(data)
        path = (row.texts(3) or [''])[0]
        intro = leaf(path).endswith('_title_video')
        story = path.startswith('Scenario/')
        if not story and not path.startswith('Video/Main_Digest'):
            continue
        # Event intros stay as they are: in English, and out of the gallery.
        entry = film(library, number, row, japanese, korean, intro)
        if not entry:
            continue
        if story:
            stories[str(number)] = stories[leaf(path)] = entry
        if not intro:
            films[str(number)] = entry
    promoted, listed = promotions(library)
    gallery = {'scenes': scenes(db, films), 'promotions': listed, 'recaps': recaps(db, films), 'films': films | promoted}
    db.close()
    # Some entries are listed in both, and repeating this does not change them.
    entries = [*stories.values(), *gallery['films'].values()]
    keep_languages(entries, languages)
    index = {key: [entry['video'].get('en') or next(iter(entry['video'].values())), entry['sound']]
             for key, entry in stories.items()}
    names = files(entries)
    library.copy(out / 'video', names)
    for name, value in (('index', index), ('gallery', gallery)):
        (out / 'video' / (name + '.json')).write_text(json.dumps(value), encoding='utf8')
    library.remove_others(out / 'video', names)
    print(f"{len(index) // 2} story videos, {len(gallery['promotions'])} promotional videos, {len(gallery['recaps'])} recaps")


if __name__ == '__main__':
    main()
