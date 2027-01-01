"""Make the small MemoLobbies pictures from the stills in Assets. Needs no game files.

They are ours, not the game's, so they live in UserAssets and can be deleted at any time.
"""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from PIL import Image

STILLS = Path('Assets/images')
OUT = Path('UserAssets/Previews/MemoLobbies')
# Stills show more than an open lobby does: poses.mjs fits 3072 / 0.94 units into their width, VIEW in fx.js
# shows 2782. Both are centred on the same point.
SHOWN = 2782 * 0.94 / 3072


def preview(model):
    target = OUT/(model+'.webp')
    part = target.with_suffix('.tmp')
    try:
        with Image.open(STILLS/target.name) as still:
            width, height = still.size
            x, y = width * (1 - SHOWN) / 2, height * (1 - SHOWN) / 2
            picture = still.resize((480, 270), Image.Resampling.LANCZOS, box=(x, y, width - x, height - y))
        # Where a scene is see-through, the lobby is black.
        solid = Image.new('RGB', picture.size)
        solid.paste(picture, mask=picture.getchannel('A') if picture.mode == 'RGBA' else None)
        solid.save(part, 'WEBP', quality=85, method=2)
        part.replace(target)
        return True
    except OSError as error:
        # The gallery shows the still itself instead.
        print(f'No preview for {model}: {error}', flush=True)
        return False


def previews():
    models = [memo['model'] for memo in json.loads(Path('Assets/lobbies/index.json').read_text(encoding='utf-8'))]
    OUT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor() as pool:
        made = sum(pool.map(preview, models))
    wanted = {model+'.webp' for model in models}
    for old in OUT.iterdir():
        if old.is_file() and old.name not in wanted:
            old.unlink()
    print(f'MemoLobby previews: {made} of {len(models)}', flush=True)


if __name__ == '__main__':
    previews()
