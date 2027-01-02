"""Verify every reference using only the offline library, without the game."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

assets = Path(sys.argv[1] if len(sys.argv)>1 else 'Assets')

def read(path):
    return json.loads((assets/path).read_text())

def require(folder, filename):
    if filename:
        path = assets/folder/filename
        assert path.is_file() and path.stat().st_size, path

episodes=read('library.json')
by_id = {e['id']: e for e in episodes}
ids = set(by_id)
assert len(ids)==len(episodes)
videos=read('video/index.json')
if (assets/'fonts/story.css').is_file():
    for name in ('NotoSans-Regular', 'NotoSans-Bold'):
        require('fonts', name+'.ttf')
        assert (assets/'fonts'/(name+'.ttf')).read_bytes()[:4] in (b'\x00\x01\x00\x00', b'OTTO', b'true')
scenes=set()
actors=set()
lobbies=defaultdict(set)
lines=messages=0
for e in episodes:
    for key in ('bookId', 'chapterId'):
        assert isinstance(e.get(key), str) and e[key], (e['id'], key)
    if e.get('kind') == 'chat':
        assert e['bookId'] == e['id'], e['id']
    for key in ('icon','art'):
        require('covers',e[key])
    if battle := e.get('battle'):
        assert 0 <= battle.get('boundary',0) <= len(e['groups']),e['id']
        assert e['category'] in ('Main Story','Events'),e['id']
        for key,folder in [('sound','effects'),('badge','images'),('music','music')]:
            require(folder,battle.get(key))
    if e.get('kind')=='chat' or (e['id'].startswith('t') and not e['groups']):
        rows=read('scenes/'+e['id']+'.json')
        messages+=len(rows)
        links={}
        for m in rows:
            require('images',m.get('image'))
            if m.get('story'):
                story = by_id['r' + str(m['story'])]
                assert story['bookId'] == e['bookId'], (e['id'], story['id'])
            links.setdefault(m['group'],set()).add(m.get('next'))
        seen=set()
        todo=[rows[0]['group']]
        while todo:
            group=todo.pop()
            # Some terminal messages point beyond the last group in this release.
            if group in links and group not in seen:
                seen.add(group)
                todo.extend(links[group])
        assert seen==set(links),e['id']
    else:
        assert e['groups'],e['id']
        scenes.update(e['groups'])
for group in scenes:
    rows=read(f'scenes/{group}.json')
    assert any((s.get('text') or s.get('video')) and not s.get('branch') for s in rows),group
    for s in rows:
        lines+=bool(s.get('text'))
        if s.get('anim') and s.get('bg','').endswith('_home.webp'):
            lobbies[Path(s['bg']).stem].add(s['anim'])
        for key,folder in [('bg','images'),('popup','images'),('music','music'),('sound','effects'),
                           ('korean',''),('japanese','')]:
            require(folder,s.get(key))
        # Recordings of in-game cutscenes are up to the user.
        if s.get('video') and not s['video'].startswith('sccutscene_'):
            for f in videos[s['video']]:
                require('video',f)
        for cue in s.get('cues',[]):
            if cue['model']:
                actors.add(cue['model'])
if (assets/'scenes/band.json').is_file():
    band=read('scenes/band.json')
    for stat in band['stats'].values():
        assert str(stat['label']) in band['labels'],stat
        if stat['icon']:
            require('covers',stat['icon'].lower()+'.webp')
if (assets/'scenes/frulink.json').is_file():
    board=read('scenes/frulink.json')
    for post in board['posts']:
        profile=board['profiles'][str(post['profile'])]
        for label in (post['text'],profile['name'],profile['handle']):
            assert str(label) in board['labels'],post
        for name in [profile['icon'],*post.get('images',[])]:
            require('covers',name+'.webp')
if (assets/'scenes/event-lobbies.json').is_file():
    for picture in read('scenes/event-lobbies.json').values():
        require('covers',picture)
if (assets/'scenes/students.json').is_file():
    catalog=read('scenes/students.json')
    for number,student in catalog['students'].items():
        assert number in catalog['profiles'],number
        assert str(student.get('school',catalog['ui']['Age'])) in catalog['labels'],number
        require('cast',student['rig']+'.json')
        for key in ('background','weapon','style'):
            require('covers',student.get(key))
        require('covers',student.get('item',{}).get('picture'))
        if 'change' in student:
            assert str(student['change']['profile']) in catalog['profiles'],number
if (assets/'scenes/student-lines.json').is_file():
    for number,spoken in read('scenes/student-lines.json').items():
        for line in (line for group in spoken.values() for line in group):
            assert line['parts'] and all(part['text'] for part in line['parts']),number
            for part in line['parts']:
                for voice in part.get('voices',{}).values():
                    require('',voice)
if (assets/'scenes/menu-music.json').is_file():
    for songs in read('scenes/menu-music.json').values():
        for song in songs.values():
            require('music',song)
if (assets/'video/gallery.json').is_file():
    films=read('video/gallery.json')
    for film in films['films'].values():
        for version in filter(None,(film,film.get('korean'))):
            require('video',version['sound'])
            for picture in version['video'].values():
                require('video',picture)
    for listed in films['promotions']+films['recaps']:
        assert listed['film'] in films['films'],listed
    assert all(number in films['films'] for _,number in films['scenes'])
gallery=[]
if (assets/'lobbies/index.json').is_file():
    gallery=read('lobbies/index.json')
    assert len({m['model'] for m in gallery}) == len(gallery)
    for memo in gallery:
        assert memo['model'] in lobbies and memo['name'],memo['model']
        require('images',memo['model']+'.webp')
        require('music',memo['music'])
        for box in memo['zones']:
            assert box['w'] > 0 and box['h'] > 0,(memo['model'],box)
            if box.get('bone'):
                assert len(box['limits'])==4,box
                for field in ('dragSpeed', 'releaseSpeed'):
                    if field in box:
                        assert 0 < box[field] <= 1,box
if (assets/'live/index.json').is_file():
    live=read('live/index.json')
    for memo in gallery:
        assert memo['model']+'.webp' in live,memo['model']
    for name,scene in live.items():
        for rig in scene['layers']+scene['intro']:
            require('live',rig+'.skel')
            require('live',rig+'.atlas')
        for clip in scene['voices'].values():
            for path in clip.values():
                require('live',path)
        sounds=scene.get('sounds',{})
        singles=[sound for rig in sounds.get('clips',{}).values() for clip in rig.values() for sound in clip]
        for sound in [*sounds.get('opening',[]),*singles,*([sounds['ambient']] if 'ambient' in sounds else [])]:
            for path in sound['files']:
                require('live',path)
for model in actors:
    data=read('cast/'+model+'.json')
    assert 'default' in data['poses']
    for layer in data['layers']:
        require('cast',layer['page']+'.webp')
        assert len(layer['uv'])==len(layer['xy'])
        assert all(0<=2*i<len(layer['xy']) for i in layer['triangles'])
print(Counter(e['category'] for e in episodes))
print(f'Checked {len(scenes)} scenes, {lines} text entries, {messages} messages, {len(actors)} character models and {len(gallery)} Memorial Lobbies.')
