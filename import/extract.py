"""Read-only import of the Global PC release. Run from the project root."""
from pathlib import Path
import os, shutil, struct, re, json
import sqlcipher3

root = Path(os.environ.get('BA_RESOURCE_ROOT', 'BlueArchive/BlueArchive_Data/StreamingAssets/PUB/Resource')).resolve()
stream = root.parent.parent
out = Path('Assets')
work = Path('.import')

def load_bundle(path):
    """Read bundled Unity resources, including long Windows installation paths."""
    import UnityPy
    name = os.path.abspath(path)
    if os.name == 'nt' and not name.startswith('\\\\?\\'):
        name = '\\\\?\\UNC\\'+name[2:] if name.startswith('\\\\') else '\\\\?\\'+name
    # Resource streams are embedded inside these bundles. Loading the bytes
    # avoids filesystem adapters removing the Windows extended-path prefix.
    return UnityPy.load(Path(name).read_bytes())

def open_tables(path, key=None):
    db = sqlcipher3.connect(path.resolve().as_uri()+'?mode=ro&immutable=1', uri=True)
    try:
        if key is not None:
            db.execute(f"""PRAGMA key="x'{key}'" """)
        db.execute('PRAGMA query_only=ON')
        db.execute('SELECT count(*) FROM sqlite_master').fetchone()
        return db
    except BaseException:
        db.close()
        raise


# Full imports run in a staging directory. Keep credentials outside it.
KEY_FILE = Path(__file__).resolve().parents[1] / '.table-format'


def save_key(key):
    import tempfile
    stream = tempfile.NamedTemporaryFile(dir=KEY_FILE.parent, prefix='.table-format.',
                                         mode='w', encoding='ascii', delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            stream.write(key + '\n')
        temp.replace(KEY_FILE)
    finally:
        temp.unlink(missing_ok=True)


def prompt_key():
    import getpass
    import sys
    import warnings
    if not sys.stdin.isatty():
        raise ValueError('ExcelDB needs a key. Run setup in a terminal or set BA_TABLE_KEY.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            key = getpass.getpass('ExcelDB key (64 hex digits, blank to cancel): ').strip()
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        key = ''
    if not key:
        raise ValueError('ExcelDB key entry cancelled. The saved key was not changed.')
    return key


def database(force_prompt=False):
    path = root / 'Preload/TableBundles/ExcelDB.db'
    with path.open('rb') as stream:
        if stream.read(16) == b'SQLite format 3\0':
            return open_tables(path)

    override = None if force_prompt else os.getenv('BA_TABLE_KEY')
    key = override
    if not key and not force_prompt and KEY_FILE.is_file():
        key = KEY_FILE.read_text('ascii', errors='replace').strip()
    while True:
        entered = not key
        if entered:
            key = prompt_key()
        if not re.fullmatch('[a-fA-F0-9]{64}', key):
            problem = 'Expected 64 hexadecimal digits.'
        else:
            try:
                db = open_tables(path, key)
            except sqlcipher3.DatabaseError as error:
                if getattr(error, 'sqlite_errorcode', None) != 26:  # SQLITE_NOTADB
                    raise
                problem = 'Cannot read ExcelDB. Check the key and database version.'
            else:
                if entered:
                    try:
                        save_key(key)
                    except OSError:
                        db.close()
                        raise
                return db
        if override:
            raise ValueError(problem + ' Correct the override or run setup with --prompt-table-key.')
        print(problem, flush=True)
        key = None


def scenario_content_types():
    """Read FlatData.ScenarioContentType from the PC client's IL2CPP v31 metadata."""
    source = root.parents[2] / 'il2cpp_data/Metadata/global-metadata.dat'
    if not source.is_file():
        return {}
    data = source.read_bytes()
    if struct.unpack_from('<II', data) != (0xFAB11BAF, 31):
        return {}

    def section(index, stride):
        start, size = struct.unpack_from('<II', data, 8 + 8 * index)
        if size % stride or start + size > len(data):
            raise ValueError('Unexpected metadata table layout')
        return memoryview(data)[start:start + size]

    strings = bytes(section(2, 1))
    def name(offset):
        return strings[offset:strings.index(0, offset)].decode('utf8')

    types = section(19, 88)
    for pos in range(0, len(types), 88):
        label, ns = struct.unpack_from('<II', types, pos)
        if name(label) != 'ScenarioContentType' or name(ns) != 'FlatData':
            continue
        first = struct.unpack_from('<I', types, pos + 32)[0]
        count = struct.unpack_from('<H', types, pos + 68)[0]
        fields, constants = section(11, 12), section(8, 1)
        result = {}
        for field, _, offset in struct.iter_unpack('<iii', section(7, 12)):
            if not first < field < first + count:  # skip value__
                continue
            # Positive enum values below 64 use a single compressed signed byte.
            if offset < 0 or constants[offset] >= 128 or constants[offset] & 1:
                continue
            key = name(struct.unpack_from('<I', fields, field * 12)[0])
            if re.fullmatch('[A-Za-z0-9_]+', key):
                result[constants[offset] >> 1] = key
        return result
    return {}

def save_table(db, name):
    # --scripts-only and --battles-only replace the tables of the active library.
    work.mkdir(exist_ok=True)
    partial = work/(name+'.bin.part')
    with partial.open('wb') as f:
        for (row,) in db.execute(f'SELECT Bytes FROM {name}DBSchema ORDER BY rowid'):
            f.write(struct.pack('<I', len(row)))
            f.write(row)
    partial.replace(work/(name+'.bin'))

def tables(names=None):
    work.mkdir(exist_ok=True)
    if not names or 'ContentsScenario' in names:
        try:
            types = scenario_content_types()
        except (OSError, ValueError, IndexError, struct.error) as error:
            print('Cannot read ScenarioContentType:', error)
            types = {}
        (work/'ScenarioContentType.json').write_text(json.dumps(types), encoding='utf8')
    db = database()
    for name in names or ('ScenarioMode','ScenarioCharacterName','ScenarioBGName','BGM','BGM_Global','AcademyFavorSchedule',
                 'Character','Localize','LocalizeEtc','LocalizeCharProfile','AcademyMessanger','EventContentScenario','EventContentStage','ContentsScenario',
                 'ScenarioTransition','ScenarioBGEffect','ScenarioCharacterEmotion','ScenarioScript'):
        print('Reading', name, flush=True)
        save_table(db, name)
    db.close()

def catalog():
    with (root/'Catalog/MediaResources/MediaCatalog.bytes').open('rb') as f:
        def number():
            return int.from_bytes(f.read(4),'little')
        def string():
            number()
            return f.read(number()).decode()
        assert f.read(1)==b'\x02'
        for _ in range(number()):
            string()
            f.read(1)
            yield Path(string()), number(), number()

def end(b,i):
    if b.startswith(b'\xff\xd8',i):
        # Skip APP/EXIF segments, which can contain complete JPEG thumbnails.
        j=i+2
        while b[j]==255 and b[j+1]!=218:
            j+=2+int.from_bytes(b[j+2:j+4],'big')
        return b.index(b'\xff\xd9',j)+2
    if b.startswith(b'\x89PNG',i):
        return b.index(b'IEND\xaeB\x60\x82',i)+8
    if b.startswith(b'OggS',i):
        j=b.index(b'OggS\x00\x04',i)
        return j+27+b[j+26]+sum(b[j+27:j+27+b[j+26]])
    raise ValueError(f'Unexpected media at offset {i}')

def media():
    paths=list(catalog())
    for bucket,code in [('Preload',2),('GameData',3)]:
        base=root/bucket/'MediaResources'
        for f in [*base.glob('UIs/**/*.molru'),base/'Audio/BGM.molru']:
            folder=f.relative_to(base).with_suffix('')
            files=[p for p,c,_ in paths if c==code and p.parent==folder]
            dest=out/('music' if f.stem=='BGM' else 'images')
            dest.mkdir(exist_ok=True,parents=True)
            data=f.read_bytes()
            i=53
            for path in files:
                j=end(data,i)
                (dest/path.name.lower()).write_bytes(data[i:j])
                i=j
            if len(data)-i != int.from_bytes(data[-4:],'little')+4:
                raise ValueError(f'Catalog mismatch in {f}')
            print(f.name,len(files),flush=True)
    # Themes come from the extracted BGM bundle; loose files are only a fallback.
    for name in ('theme_01.ogg','theme_12.ogg'):
        target=out/'music'/name
        loose=stream/'Audio/BGM'/name.capitalize()
        if not target.is_file() and loose.is_file():
            shutil.copyfile(loose,target)
        if not target.is_file():
            print(f'Warning: {name} was not found in the extracted music', flush=True)

if __name__=='__main__':
    tables()
    media()
