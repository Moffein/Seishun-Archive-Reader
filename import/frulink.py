"""Export the posts of FruLink, the message board of the Main Story's second act.

The viewer shows the board in every chapter of Act 2 (frulink.js). It reads Assets/scenes/frulink.json,
and leaves the board out without it. Texts are stored by their Localize ID, so that fan translations
of the Localize table apply to them like to any other label (ui_keys.py).
"""
from collections import defaultdict
from pathlib import Path
import struct

import sqlcipher3
import xxhash

from extract import database, load_bundle, out, root
from fan_translations.tables import localized
from flatbuffer import FlatRow
from story_labels import write_catalog
from ui_assets import atlas_sprites

# Labels that no table of the board refers to, by the hash of their name: "FruLink" and "In Operation".
NAME, STATUS = (xxhash.xxh32_intdigest(key) for key in (b'SNS_Icon_Title_MainStory', b'UI_SNS_INFO_ON'))
SPRITES = {'SNS_MainStory_01', 'SNS_Icon_Title', 'SNS_ImgFont_Title', 'SNS_PopupDeco_1', 'SNS_PopupDeco_2',
           'SNS_Icon_Admin', 'SNSPost_Icon_Favor', 'SNSPost_Icon_Repost'}
# Pictures with writing have a version for some languages, named like SNS_Post_Image_002_Kr.
VERSIONS = {'_en': 'en', '_jp': 'ja', '_kr': 'ko', '_th': 'th', '_tw': 'zh-TW'}


def read_rows(db, table):
    for data, in db.execute(f'SELECT Bytes FROM {table}DBSchema'):
        yield FlatRow(data)


def leaf(path):
    return Path(path).name.lower()


def unlocks(db, posts):
    """Find the story that gives out each post. The game treats a post as one of the story's rewards."""
    types = defaultdict(dict)
    for row in read_rows(db, 'ScenarioModeReward'):
        types[row.int32(4)].setdefault(row.int64(5), row.int64(1))
    # The number of this type of reward can change, but nothing else refers to most of the posts.
    rewards = max(types.values(), key=lambda found: len(found.keys() & posts) - len(found.keys() - posts), default={})
    if len(rewards.keys() & posts) - len(rewards.keys() - posts) < len(posts) / 2:
        print('The game data does not link the FruLink posts to chapters. Leaving out the chapter dividers.')
        return {}
    stories = {}
    for row in read_rows(db, 'ScenarioMode'):
        if reward := row.int64(23):
            stories.setdefault(reward, row.int64(1))
    return {post: stories[reward] for post, reward in rewards.items() if post in posts and reward in stories}


def read_posts(db):
    """List the threads from old to new. Replies follow the post that the game attaches them to."""
    rows = sorted(read_rows(db, 'SNSPost'), key=lambda row: row.int64(1))
    stories = unlocks(db, {row.int64(1) for row in rows})
    replies = defaultdict(list)
    for row in rows:
        replies[row.int64(3)].append(row)
    posts = []

    def add(row, level):
        number = row.int64(1)
        post = dict(id=number, profile=row.int64(5), text=row.uint32(6), level=level,
                    images=[leaf(path) for path in row.texts(7)], reposts=row.int64(9), likes=row.int64(11),
                    repostedBy=row.int64(4), story=stories.get(number))
        posts.append({key: value for key, value in post.items() if value or key in ('id', 'profile', 'text')})
        for reply in replies[number]:
            add(reply, level + 1)

    for row in replies[0]:
        add(row, 0)
    if len(posts) != len(rows):
        raise ValueError('replies to unknown posts')
    return posts


def read_tables(db):
    board = next((row for row in read_rows(db, 'SNSInfo')), None)
    posts = read_posts(db)
    used = {post['profile'] for post in posts} | {post.get('repostedBy') for post in posts}
    profiles = {row.int64(1): dict(name=row.uint32(4), handle=row.uint32(5), icon=leaf(row.text(3)),
                                   verified=row.boolean(6))
                for row in read_rows(db, 'SNSProfile') if row.int64(1) in used}
    if not board or not posts:
        raise ValueError('no posts')
    if missing := used - {None} - profiles.keys():
        raise ValueError(f'missing accounts {sorted(missing)}')
    info = dict(name=NAME, status=STATUS, title=board.uint32(4), description=board.uint32(6))
    wanted = {*info.values(), *(post['text'] for post in posts),
              *(profile[key] for profile in profiles.values() for key in ('name', 'handle'))}
    labels = {row.uint32(1): localized(row, 2) for row in read_rows(db, 'Localize') if row.uint32(1) in wanted}
    if missing := {post['text'] for post in posts} - labels.keys():
        raise ValueError(f'missing texts {sorted(missing)}')
    return dict(info=info, profiles=profiles, posts=posts, labels=labels)


def pictures():
    """Load the profile pictures and the pictures in posts."""
    found = {}
    for path in sorted(root.glob('*/Windows/uis-01_common-49_sns-*.bundle')):
        for obj in load_bundle(path).objects:
            if obj.type.name == 'Texture2D':
                found[obj.peek_name().lower()] = obj.read().image
    return found


def export(db):
    catalog = read_tables(db)
    found = pictures()
    found.update((name.lower(), sprite) for name, sprite in atlas_sprites('SNS', SPRITES).items())
    dest = out / 'covers'
    dest.mkdir(parents=True, exist_ok=True)
    for name, picture in found.items():
        picture.save(dest / (name + '.webp'), lossless=True)
    images = {name for post in catalog['posts'] for name in post.get('images', ())}
    wanted = images | {profile['icon'] for profile in catalog['profiles'].values()} | {n.lower() for n in SPRITES}
    if missing := wanted - found.keys():
        print('Missing FruLink pictures:', sorted(missing))
    # The viewer uses the picture of the post itself for every other language.
    catalog['versions'] = {name: languages for name in sorted(images) if (languages := {
        language: name + ending for ending, language in VERSIONS.items() if name + ending in found})}
    write_catalog(out / 'scenes' / 'frulink.json', catalog)
    stories = {post['story'] for post in catalog['posts'] if 'story' in post}
    linked = sum('story' in post for post in catalog['posts'])
    print(f"FruLink: {len(catalog['posts'])} posts by {len(catalog['profiles'])} accounts, "
          f"{linked} of them from {len(stories)} stories", flush=True)


def frulink():
    """The board is optional, so an unexpected game build must not stop a full import."""
    db = database()
    try:
        export(db)
    except (ValueError, struct.error, sqlcipher3.Error) as error:
        print(f'Skipping FruLink: {error}', flush=True)
        return False
    finally:
        db.close()
    return True
