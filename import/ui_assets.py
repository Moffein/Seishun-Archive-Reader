import struct

import UnityPy

from extract import load_bundle, out, root


def momotalk_peach(dest):
    # UIAcademyMessanger/Popup/Base/Top/Icon uses this sprite in CommonUGUI.
    path = root.parents[2] / 'resources.assets'
    if path.is_file():
        env = UnityPy.load(str(path))
        for obj in env.objects:
            if obj.type.name == 'Sprite' and obj.peek_name() == 'School_Icon_MomoTalk':
                dest.mkdir(parents=True, exist_ok=True)
                obj.read().image.save(dest / 'school_icon_momotalk.webp', lossless=True)
                return
    print('Missing UI sprite: School_Icon_MomoTalk')

def story_background(dest):
    dest.mkdir(parents=True, exist_ok=True)
    export_sprites(dest, [
        # UIScenarioMode_MainChapter: BG and its two translucent pattern layers.
        ('uis-00_images-bg-*.bundle', {'Scenario_Bg'}),
        ('uis-00_images-formation-*.bundle', {'UITex_BGPoliLight_1', 'UITex_BGPoliLight_4'}),
    ])

def ui_sprites(dest):
    momotalk_peach(dest)
    story_background(dest)
    export_sprites(dest, [
        ('*addressableasset-uis-_mxprolog-*.bundle', {'Scenario_Title_Deco', 'Scenario_Title_Frame'}),
        ('*uis-00_images-imagefont-*.bundle', {'ImgFont_B-day', 'ImgFont_HappyBirthday'}),
        ('uis-00_images-_mxload-*.bundle', {'Icon_Momotalk_BirthdayHat', 'Momotalk_Birthday_Deco'}),
    ])

def export_sprites(dest, sprites):
    for pattern, names in sprites:
        for path in sorted(root.glob('*/Windows/' + pattern)):
            for obj in load_bundle(path).objects:
                if obj.type.name != 'Texture2D':
                    continue
                texture = obj.read()
                if texture.m_Name in names:
                    texture.image.save(dest / (texture.m_Name.lower() + '.webp'), lossless=True)
                    names.remove(texture.m_Name)
            if not names:
                break
        if names:
            print('Missing UI sprites:', sorted(names))

def sprite_bounds(data, name):
    """Find a sprite in an NGUI atlas: its name, then left, top, width and height."""
    encoded = name.encode()
    marker = struct.pack('<I', len(encoded)) + encoded
    pos = data.find(marker)
    end = (pos + len(marker) + 3) & ~3  # Strings are padded to four bytes.
    return struct.unpack_from('<4i', data, end) if pos >= 0 and end + 16 <= len(data) else None

def atlas_sprites(atlas, names):
    """Cut sprites out of an atlas. Its texture and behaviour are separate objects with the same name."""
    sheet, bounds = None, {}
    for path in sorted(root.glob('*/Windows/assets-_mx-uis-atlas-*.bundle')):
        for obj in load_bundle(path).objects:
            if obj.type.name not in ('MonoBehaviour', 'Texture2D') or obj.peek_name() != atlas:
                continue
            if obj.type.name == 'Texture2D':
                sheet = obj.read().image
                continue
            data = obj.get_raw_data()
            for name in names - bounds.keys():
                if found := sprite_bounds(data, name):
                    bounds[name] = found
        if sheet is not None and bounds.keys() == names:
            break
    sprites = {}
    for name, (x, y, width, height) in bounds.items():
        if sheet is not None and 0 <= x < x + width <= sheet.width and 0 <= y < y + height <= sheet.height:
            sprites[name] = sheet.crop((x, y, x + width, y + height))
    return sprites

def story_event_titles():
    # Localized title art only. Event_Enter_* is a separate button sprite.
    dest = out / 'covers'
    import re
    title = re.compile(r'event_[0-9]+_(?:en|kr|th|tw)')
    exported = set()
    for path in sorted(root.glob('*/Windows/*uis-01_common-27_eventcontent-enter_parcel-*.bundle')):
        for obj in load_bundle(path).objects:
            if obj.type.name != 'Texture2D':
                continue
            name = (obj.peek_name() or '').lower()
            if not title.fullmatch(name) or name in exported:
                continue
            dest.mkdir(parents=True, exist_ok=True)
            obj.read().image.save(dest / (name + '.webp'), lossless=True)
            exported.add(name)
    print(f'Event titles: {len(exported)} in {dest}', flush=True)
    if not exported:
        print('No event titles found. Check BA_RESOURCE_ROOT.')
    return bool(exported)
