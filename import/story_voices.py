from collections import defaultdict

import xxhash

from extract import catalog, end, out, root, work
from flatbuffer import rows


def voices():
    # ScenarioScript voice hashes use the entire unsigned 32-bit range.
    wanted = {voice for row in rows(work / 'ScenarioScript.bin')
              if (voice := row.uint32(14, None)) is not None}
    groups=defaultdict(list)
    for path,bucket,kind in catalog():
        if kind==1 and 'VOC_' in str(path):
            groups[bucket,path.parent].append((path,xxhash.xxh32(path.stem.encode()).intdigest()))
    for lang in ['kr','jp']:
        dest=out/lang
        dest.mkdir(exist_ok=True)
        for (bucket,folder),entries in groups.items():
            if lang.upper()!=folder.parts[1][-2:] or not any(k in wanted for _,k in entries): continue
            path=root/('Preload' if bucket==2 else 'GameData')/'MediaResources'/folder.with_suffix('.molru')
            if not path.exists(): continue
            b=path.read_bytes()
            i=53
            for file,key in entries:
                j=end(b,i)
                if key in wanted: (dest/f'{key}.ogg').write_bytes(b[i:j])
                i=j
            if len(b)-i!=int.from_bytes(b[-4:],'little')+4: raise ValueError(path)
        print(lang,len(list(dest.iterdir())),flush=True)
