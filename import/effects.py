"""Export scenario sound effects referenced by the imported scripts."""
from pathlib import Path

from audio_clips import decode
from extract import load_bundle, out, root, work
from flatbuffer import rows

dest = out/'effects'
dest.mkdir(exist_ok=True)
wanted = {row.text(4).lower() for row in rows(work/'ScenarioScript.bin')}
for path in root.glob('*/Windows/*sfx_scenarioeffect-*.bundle'):
    for obj in load_bundle(path).objects:
        if obj.type.name != 'AudioClip':
            continue
        name = Path(obj.peek_name().lower()).name
        if name in wanted:
            (dest/(name+'.wav')).write_bytes(decode(obj))
print(len(list(dest.glob('*.wav'))), 'sound effects')
