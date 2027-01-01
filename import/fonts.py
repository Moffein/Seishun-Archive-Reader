"""Import the story fonts for all supported text languages from a user-supplied installation."""
from pathlib import Path
from extract import root, load_bundle

# Regular and bold story slots. Game medium faces fill the regular slot.
FAMILIES = {
    'en': ('NotoSans-Regular', 'NotoSans-Bold'),
    'ko': ('MainFont', 'MainFont_Bold'),  # GyeonggiTitle
    'ja': ('MPLUS1p-Medium', 'MPLUS1p-Bold'),
    'th': ('RSU_Regular', 'RSU_BOLD'),
    'zh-TW': ('NotoSansTC-Medium', 'NotoSansTC-Bold'),
}
FONTS = {name for pair in FAMILIES.values() for name in pair}


def fonts():
    found = {}
    # These preload bundles also work when only the Resource folder was supplied.
    candidates = sorted((root/'Preload/Windows').glob('*-uis-_mxcommon-*.bundle'))
    candidates += sorted((root/'GameData/Windows').glob('*-.ttf-*.bundle'))
    for path in candidates:
        for obj in load_bundle(path).objects:
            if obj.type.name != 'Font':
                continue
            font = obj.read()
            if font.m_Name in FONTS and font.m_FontData:
                found[font.m_Name] = bytes(font.m_FontData)
        if found.keys() == FONTS:
            break
    missing = set(FAMILIES['en']) - found.keys()
    if missing:
        raise ValueError('Cannot find the English story fonts: '+', '.join(sorted(missing)))
    out = Path('Assets/fonts')
    out.mkdir(parents=True, exist_ok=True)
    css = []
    for language, pair in FAMILIES.items():
        missing = set(pair) - found.keys()
        if missing:
            print(f'Skipping {language}, missing fonts: {sorted(missing)}', flush=True)
            continue
        family = 'Archive Story' if language == 'en' else 'Archive Story ' + language
        for name, weight in zip(pair, (400, 700)):
            data = found[name]
            if data[:4] not in (b'\x00\x01\x00\x00', b'OTTO', b'true'):
                raise ValueError('Invalid font data for '+name)
            # The viewer serves .ttf URLs. Preserve the original sfnt bytes
            # and advertise OpenType/CFF correctly for Noto Sans TC.
            kind = 'opentype' if data[:4] == b'OTTO' else 'truetype'
            (out/(name+'.ttf')).write_bytes(data)
            css.append(
                '@font-face {\n'
                f"  font-family: '{family}';\n"
                f"  src: url('/fonts/{name}.ttf') format('{kind}');\n"
                f'  font-weight: {weight};\n'
                '  font-style: normal;\n'
                '  font-display: block;\n'
                '}\n')
            print(f'Imported {name} ({len(data)} bytes)', flush=True)
        if language != 'en':
            css.append(
                f'#stage[lang="{language}"] {{\n'
                f"  font-family: '{family}', 'Archive Story', 'DejaVu Sans', Arial, sans-serif;\n"
                '}\n')
    # Publish the stylesheet after the font files are ready.
    (out/'story.css').write_text('\n'.join(css), encoding='utf-8')


if __name__ == '__main__':
    fonts()
