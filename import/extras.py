from band_stories import band_stories
from event_lobbies import event_lobbies
from extract import out
from frulink import frulink
from menu_music import menu_music
from story_covers import covers
from story_items import valentine_items
from story_labels import ui_labels
from story_voices import voices
from students import student_info
from ui_assets import story_background, story_event_titles


if __name__=='__main__':
    import sys
    if sys.argv[1:] == ['--story-background']:
        story_background(out / 'covers')
        raise SystemExit(0)
    if sys.argv[1:] == ['--ui-labels']:
        ui_labels()
        raise SystemExit(0)
    if sys.argv[1:] == ['--localization-items']:
        raise SystemExit(0 if valentine_items(all_items=True) else 1)
    if sys.argv[1:] == ['--valentines']:
        raise SystemExit(0 if valentine_items() else 1)
    if sys.argv[1:] == ['--band']:
        raise SystemExit(0 if band_stories() else 1)
    if sys.argv[1:] == ['--menu-music']:
        raise SystemExit(0 if menu_music() else 1)
    if sys.argv[1:] == ['--frulink']:
        raise SystemExit(0 if frulink() else 1)
    if sys.argv[1:] == ['--event-lobbies']:
        raise SystemExit(0 if event_lobbies() else 1)
    if sys.argv[1:] == ['--student-info']:
        raise SystemExit(0 if student_info() else 1)
    if sys.argv[1:] == ['--event-titles']:
        raise SystemExit(0 if story_event_titles() else 1)
    voices()
    covers()
    menu_music()
    frulink()
    event_lobbies()
    student_info()
