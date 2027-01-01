from pathlib import Path

from band_stories import band_stories
from extract import load_bundle, out, root
from story_items import valentine_items
from story_labels import write_catalog
from ui_assets import story_event_titles, ui_sprites


def field_subquests():
    # The Sub asset name ends with a three-digit quest suffix. Several
    # interaction IDs can belong to the same side story.
    import re
    prefixes = set()
    for folder in ('GameData', 'Preload'):
        for bundle in (root / folder / 'Windows').glob('field-quest-sub-*.bundle'):
            for path in load_bundle(bundle).container:
                match = re.fullmatch(r'Sub([0-9]+)[0-9]{3}', Path(path).stem, re.I)
                if match:
                    prefixes.add(int(match.group(1)))
    write_catalog(out / 'scenes' / 'field-subquests.json', sorted(prefixes))


def covers():
    field_subquests()
    dest=out/'covers'
    dest.mkdir(exist_ok=True)
    valentine_items(all_items=True)
    band_stories()
    ui_sprites(dest)
    story_event_titles()
    for group in ['03_scenario-05_mode','03_scenario-06_event','01_common-01_character']:
        for f in sorted(root.glob('*/Windows/*uis-'+group+'-*.bundle')):
            for o in load_bundle(f).objects:
                if o.type.name!='Texture2D':continue
                obj=o.read()
                name=Path(obj.m_Name).name.lower()
                if not name or 'atlas' in name:continue
                img=obj.image
                img.thumbnail((1280,900))
                img.save(dest/(name+'.webp'),quality=92,method=2)
        print(group,flush=True)
