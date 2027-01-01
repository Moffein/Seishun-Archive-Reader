"""Run with python tests/videos.py. Builds its own game tables and files, no game files required."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from table_rows import record

ROOT = Path(__file__).resolve().parents[1]


def pictures(number, stem, **names):
    return number, record(_1=number, **{f'_{column}': stem + names.get(language, '_' + language)
                                        for language, column in (('kr', 2), ('th', 4), ('tw', 6), ('en', 8))})


class Videos(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.game = self.work / 'game'
        (self.game / 'Preload/TableBundles').mkdir(parents=True)
        self.db = sqlite3.connect(self.game / 'Preload/TableBundles/ExcelDB.db')
        self.addCleanup(self.db.close)
        for table in ('Video', 'Video_Global_JP', 'Video_Global_KR', 'ScenarioModeDigest'):
            self.db.execute(f'CREATE TABLE {table}DBSchema (Id INTEGER, Bytes BLOB)')
        for table in ('ScenarioScript', 'LocalizeEtc'):
            self.db.execute(f'CREATE TABLE {table}DBSchema (Bytes BLOB)')

        song, plain, intro = 'Scenario/Event/1_ED', 'Scenario/Main/2_SC', 'Scenario/Event/3_Title'
        recap = 'Video/Main_Digest_1_1_260729'
        self.add('Video', 11000, _3=[song + '_Video', song + '_Video_kr'], _5=[song + '_Sound', song + '_Sound_kr'])
        self.add('Video', 11001, _3=[plain + '_Video'], _5=[plain + '_Sound'])
        self.add('Video', 10000, _3=[intro + '_Video'], _5=[intro + '_Sound'])
        self.add('Video', 21000, _3=[recap, recap + '_kr'], _5=['Audio/Videos/Main_Digest_1_1_Sound'])
        self.add('Video', 6000, _3=['Video/Gacha_Banner'], _5=['0'])
        for row in (pictures(11000, song + '_Video'), pictures(10000, intro + '_Video'), pictures(21000, recap)):
            self.db.execute('INSERT INTO Video_Global_JPDBSchema VALUES (?, ?)', row)
        self.db.execute('INSERT INTO Video_Global_KRDBSchema VALUES (?, ?)', pictures(11000, song + '_Video_krvoice'))
        self.add('ScenarioModeDigest', 1, _3=1, _4='Uis/Digest_1_1', _5=21000, _6=77)
        self.db.execute('INSERT INTO LocalizeEtcDBSchema VALUES (?)', (record(_1=77, _10='Prologue', _11='First day'),))
        for scene, script in ((5, '#hidemenu\n#videons2;11000'), (5, '#video;11000'), (6, '#VIDEO;11001'),
                              (7, '#video;10000'), (8, '#timeline;11000')):
            self.db.execute('INSERT INTO ScenarioScriptDBSchema VALUES (?)', (record(_1=scene, _9=script),))

        for name in [song + end for end in ('_Video_en.mp4', '_Video_kr.mp4', '_Video_krvoice_en.mp4', '_Sound.ogg',
                                            '_Sound_kr.ogg')] + [
                plain + '_Video.mp4', plain + '_Sound.ogg', intro + '_Video_en.mp4', intro + '_Video_kr.mp4',
                intro + '_Sound.ogg', recap + '_en.mp4', 'Audio/Videos/Main_Digest_1_1_Sound.ogg',
                'Video/Gacha_Banner.mp4', 'Cafe/PV/EV_Dessert_Video-v.mp4', 'Cafe/PV/PV_10_Video.mp4',
                'Cafe/PV/PV_10_Sound.ogg', 'Cafe/PV/PV_2_Video-v.mp4', 'Cafe/PV/PV_2_Video-kr.mp4',
                'Cafe/PV/PV_2_Sound.ogg', 'Cafe/PV/PV_2_Ep_Video-v.mp4', 'Cafe/PV/PV_2_Ep_Sound.ogg',
                'Cafe/PV/PV_2_Ep_Sound_KR.ogg']:
            path = self.game / 'GameData/MediaResources' / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)

    def add(self, table, number, **slots):
        self.db.execute(f'INSERT INTO {table}DBSchema VALUES (?, ?)', (number, record(_1=number, **slots)))

    def run_import(self, *languages):
        self.db.commit()
        result = subprocess.run([sys.executable, '-B', ROOT / 'import/videos.py',
                                 *(['--languages', *languages] if languages else [])], cwd=self.work, text=True,
                                env=dict(os.environ, BA_RESOURCE_ROOT=str(self.game)), capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.folder = self.work / 'Assets/video'
        return [json.loads((self.folder / (name + '.json')).read_text('utf8')) for name in ('index', 'gallery')]

    def test_languages_and_voices(self):
        index, gallery = self.run_import()
        self.assertEqual(gallery['films']['11000'], {
            'video': {'en': '1_ed_video_en.mp4', 'ko': '1_ed_video_kr.mp4'}, 'sound': '1_ed_sound.ogg',
            'korean': {'video': {'en': '1_ed_video_krvoice_en.mp4'}, 'sound': '1_ed_sound_kr.ogg'}})
        self.assertEqual(gallery['films']['11001'], {'video': {'en': '2_sc_video.mp4'}, 'sound': '2_sc_sound.ogg'})
        self.assertEqual(index['11000'], ['1_ed_video_en.mp4', '1_ed_sound.ogg'])
        self.assertEqual(index['1_ed_video'], index['11000'])

    def test_intros_stay_out_of_the_gallery(self):
        index, gallery = self.run_import()
        self.assertEqual(index['10000'], ['3_title_video_en.mp4', '3_title_sound.ogg'])
        self.assertNotIn('10000', gallery['films'])
        self.assertFalse((self.folder / '3_title_video_kr.mp4').exists())
        self.assertEqual(gallery['scenes'], [[5, '11000'], [6, '11001']])

    def test_promotions_in_order_with_the_names_the_game_uses(self):
        _, gallery = self.run_import()
        self.assertEqual(gallery['promotions'], [{'film': 'pv_2', 'title': '2nd PV'}, {'film': 'pv_2_ep', 'title': '2.5th PV'},
                                                 {'film': 'pv_10', 'title': '10th PV'}])
        self.assertEqual(gallery['films']['pv_2']['video'], {'en': 'pv_2_video-v.mp4', 'ko': 'pv_2_video-kr.mp4'})
        self.assertEqual(gallery['films']['pv_2_ep']['korean']['sound'], 'pv_2_ep_sound_kr.ogg')
        self.assertFalse(list(self.folder.glob('*dessert*')) + list(self.folder.glob('*gacha*')))

    def test_recaps_are_imported_apart_from_the_story_films(self):
        index, gallery = self.run_import()
        recap, = gallery['recaps']
        self.assertEqual((recap['film'], recap['cover'], recap['title']['en'], recap['description']['en']),
                         ('21000', 'digest_1_1.webp', 'Prologue', 'First day'))
        self.assertTrue((self.folder / 'main_digest_1_1_260729_en.mp4').is_file())
        self.assertNotIn('21000', index)

    def test_older_game_without_recaps_or_korean_pictures(self):
        self.db.execute('DROP TABLE ScenarioModeDigestDBSchema')
        self.db.execute('DROP TABLE Video_Global_KRDBSchema')
        _, gallery = self.run_import()
        self.assertEqual(gallery['recaps'], [])
        self.assertEqual(gallery['films']['11000']['korean']['video'], {'en': '1_ed_video_kr.mp4'})

    def test_only_the_chosen_languages(self):
        pick = lambda *languages: (self.run_import(*languages)[1]['films'], {path.name for path in self.folder.iterdir()})
        films, names = pick('en', 'ja')
        self.assertEqual(films['11000'], {'video': {'en': '1_ed_video_en.mp4'}, 'sound': '1_ed_sound.ogg'})
        self.assertFalse([name for name in names if 'kr' in name])
        self.assertEqual(pick('ja')[1], names)
        films, names = pick('ko')
        self.assertEqual(films['11000'], {
            'video': {'ko': '1_ed_video_kr.mp4'}, 'sound': '1_ed_sound.ogg',
            'korean': {'video': {'en': '1_ed_video_krvoice_en.mp4'}, 'sound': '1_ed_sound_kr.ogg'}})
        # Nothing may be left without a picture, and the English files of the last run are gone.
        self.assertEqual(films['11001']['video'], {'en': '2_sc_video.mp4'})
        self.assertNotIn('1_ed_video_en.mp4', names)
        self.assertIn('3_title_video_en.mp4', names)
        # Thai has no picture here, so English stands in for it.
        self.assertEqual(pick('ko', 'th')[0]['11000']['video'], {'en': '1_ed_video_en.mp4', 'ko': '1_ed_video_kr.mp4'})

    def test_index_names_an_imported_picture(self):
        index, _ = self.run_import('ko')
        self.assertEqual(index['11000'], ['1_ed_video_kr.mp4', '1_ed_sound.ogg'])
        self.assertEqual(index['10000'], ['3_title_video_en.mp4', '3_title_sound.ogg'])

    def test_files_that_the_game_lacks_are_not_deleted(self):
        self.run_import()
        (self.folder / 'older_film.mp4').write_text('x')
        self.run_import('en')
        self.assertTrue((self.folder / 'older_film.mp4').is_file())

    def test_repeating_copies_only_what_changed(self):
        self.run_import()
        kept, broken = self.folder / '2_sc_video.mp4', self.folder / '1_ed_sound.ogg'
        os.utime(kept, (1, 1))
        broken.write_text('')
        self.run_import()
        self.assertEqual(kept.stat().st_mtime, 1)
        self.assertEqual(broken.read_text(), 'Scenario/Event/1_ED_Sound.ogg')
        self.assertEqual(list(self.folder.glob('*.part')), [])


if __name__ == '__main__':
    unittest.main()
