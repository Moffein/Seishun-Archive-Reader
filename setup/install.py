"""Provision local tools and run the importer on Windows x64 or Linux x64."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile

from backups import offer_backups
from recovery import MARKER, discard, is_complete, move, recover, remove_downloads, remove_folder, remove_leftovers, setup_lock, write_text
import video_languages

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT/'.tools'
WINDOWS = os.name == 'nt'
RID = 'win-x64' if WINDOWS else 'linux-x64'


def run(command, **kwargs):
    subprocess.run([str(s) for s in command], check=True, **kwargs)


def fetch(url, action):
    """Open a download and pass it to action. Try again if the connection drops."""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                return action(response)
        except (OSError, http.client.HTTPException) as error:
            if attempt == 2:
                raise RuntimeError(f'Cannot download {url}: {error}') from error
            time.sleep(attempt+1)


def checked_archive(url, checksum, algorithm):
    target = TOOLS/'downloads'/url.rsplit('/', 1)[-1]

    def valid(path):
        with path.open('rb') as data:
            return hashlib.file_digest(data, algorithm).hexdigest().lower() == checksum.lower()

    if target.is_file() and valid(target):
        return target
    print('Downloading', target.name, flush=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name+'.part')

    def save(response):
        with partial.open('wb') as output:
            shutil.copyfileobj(response, output)
        # A connection that closes early does not always raise an error.
        if not valid(partial):
            raise OSError('the file is incomplete or its checksum does not match')

    fetch(url, save)
    partial.replace(target)
    return target


def unpack(archive, destination):
    destination.mkdir(parents=True, exist_ok=True)
    if archive.suffix == '.zip':
        with zipfile.ZipFile(archive) as source:
            for entry in source.infolist():
                if not (destination/entry.filename).resolve().is_relative_to(destination.resolve()):
                    raise ValueError('Unsafe archive entry')
            source.extractall(destination)
    else:
        with tarfile.open(archive) as source:
            source.extractall(destination, filter='data')


def install_tool(archive, destination, single_folder=False, prepare=None):
    """Unpack beside the tools first, so that a tool folder is either complete or absent."""
    with tempfile.TemporaryDirectory(dir=TOOLS, prefix='.stage-', ignore_cleanup_errors=True) as stage:
        folder = Path(stage)/'new'
        unpack(archive, folder)
        if single_folder:
            folder = next(folder.iterdir())
        if prepare:
            prepare(folder)
        write_text(folder/MARKER, archive.name)
        remove_folder(ROOT, destination)
        move(folder, destination)


def output(command):
    try:
        return subprocess.check_output([str(s) for s in command], text=True, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.CalledProcessError):
        return ''


def dotnet_ready(executable):
    sdks = output([executable, '--list-sdks'])
    runtimes = output([executable, '--list-runtimes'])
    return any(s.startswith('10.') for s in sdks.splitlines()) and 'Microsoft.AspNetCore.App 10.' in runtimes


def dotnet_tool():
    local = TOOLS/('dotnet-'+RID)/('dotnet.exe' if WINDOWS else 'dotnet')
    if (local.parent/MARKER).is_file() and dotnet_ready(local):
        return local
    system = shutil.which('dotnet')
    if system and dotnet_ready(system):
        # The start scripts prefer the local folder, so an unfinished one must not stay.
        remove_folder(ROOT, local.parent)
        return Path(system)
    releases = fetch('https://builds.dotnet.microsoft.com/dotnet/release-metadata/10.0/releases.json', json.load)
    version = releases['latest-sdk']
    file = next(f for release in releases['releases'] for sdk in release.get('sdks', [release.get('sdk', {})])
                if sdk.get('version') == version for f in sdk['files'] if f['rid'] == RID
                and f['url'].endswith('.zip' if WINDOWS else '.tar.gz'))
    install_tool(checked_archive(file['url'], file['hash'], 'sha512'), local.parent)
    if not dotnet_ready(local):
        raise RuntimeError('The local .NET SDK could not start. Check the .NET Linux system requirements on a minimal Linux installation.')
    return local


def npm_cli(node):
    candidates = [node.parent/'node_modules/npm/bin/npm-cli.js',
                  node.parent.parent/'lib/node_modules/npm/bin/npm-cli.js']
    npm = shutil.which('npm')
    if npm:
        candidates.append(Path(npm).resolve())
    return next((p for p in candidates if p.is_file() and p.suffix == '.js'), None)


def node_tool():
    local = TOOLS/('node-'+RID)/('node.exe' if WINDOWS else 'bin/node')
    folder = TOOLS/('node-'+RID)
    finished = (folder/MARKER).is_file()
    for candidate in [local if finished else None, shutil.which('node')]:
        if not candidate:
            continue
        node = Path(candidate)
        version = output([node, '--version']).strip().lstrip('v').split('.')[0]
        if version.isdigit() and int(version) >= 22 and (npm := npm_cli(node)):
            if node != local:
                # The reader prefers the local folder, so an unfinished one must not stay.
                remove_folder(ROOT, folder)
            return node, npm
    releases = fetch('https://nodejs.org/dist/index.json', json.load)
    version = next(r['version'] for r in releases if r['lts'] and int(r['version'].split('.')[0][1:]) >= 22)
    filename = f'node-{version}-'+('win-x64.zip' if WINDOWS else 'linux-x64.tar.xz')
    base = f'https://nodejs.org/dist/{version}/'
    listing = fetch(base+'SHASUMS256.txt', lambda response: response.read().decode())
    sums = dict((parts[1].lstrip('*'), parts[0]) for line in listing.splitlines() if len(parts := line.split()) == 2)
    install_tool(checked_archive(base+filename, sums[filename], 'sha256'), folder, single_folder=True)
    return local, npm_cli(local)


def install_audio_decoder(python):
    release = 'r2168'
    # SHA-256 from the official GitHub release, grouped for readability.
    if WINDOWS:
        filename = 'vgmstream-win64.zip'
        digest = ('692d45070852a35c1fa42726aa3c9de5'
                  '28e44eec925d37d99b1074256b99a229')
    else:
        filename = 'vgmstream-linux.zip'
        digest = ('2dfdfddda68e0e36e62f20dc050a4e45'
                  'f4bc3318c7efeadf8a063df646d57c84')
    folder = TOOLS/('vgmstream-'+RID)
    check = [python, ROOT/'import/audio_clips.py']
    if not (is_complete(folder, filename) and output(check)):
        url = f'https://github.com/vgmstream/vgmstream/releases/download/{release}/{filename}'

        def prepare(unpacked):
            if not WINDOWS:
                (unpacked/'vgmstream-cli').chmod(0o755)

        install_tool(checked_archive(url, digest, 'sha256'), folder, prepare=prepare)
        run(check)
    shutil.copyfile(ROOT/'NOTICE', folder/'NOTICE')


def configure_unity_exports(python):
    # UnityPy 1.25.4 imports the FMOD converter even for Texture2D.image.
    # Keep the exporter list in the managed environment limited to usable modules.
    site = subprocess.check_output(
        [str(python), '-I', '-c', "import sysconfig; print(sysconfig.get_path('purelib'))"],
        text=True,
    ).strip()
    init = Path(site)/'UnityPy/export/__init__.py'
    if not init.resolve().is_relative_to((ROOT/'.venv').resolve()):
        raise RuntimeError('Expected UnityPy inside the project virtual environment.')
    original = init.read_text(encoding='utf-8')
    updated = original.replace('    AudioClipConverter,\n', '').replace('    "AudioClipConverter",\n', '')
    if updated != original:
        # uv may hard-link package files to its shared cache. Never edit them in place.
        with tempfile.TemporaryDirectory(dir=init.parent) as folder:
            replacement = Path(folder)/init.name
            replacement.write_text(updated, encoding='utf-8')
            replacement.replace(init)
    # Exercise the same package initializer used by fresh portrait worker processes.
    run([python, '-I', '-c', 'from UnityPy.export import Texture2DConverter, SpriteHelper'])


def install_python_packages(uv):
    """Reuse the virtual environment only if an earlier run finished it with the same packages."""
    venv = ROOT/'.venv'
    python = venv/('Scripts/python.exe' if WINDOWS else 'bin/python')
    stamp = files_stamp([ROOT/'import/requirements.txt', ROOT/'import/excludes.txt'])
    check = [python, '-I', '-c', 'import sqlcipher3, xxhash; from UnityPy.export import Texture2DConverter, SpriteHelper; print(1)']
    if is_complete(venv, stamp) and output(check):
        return python
    print('Installing import dependencies', flush=True)
    # A package can be half copied and still count as installed, so start over.
    remove_folder(ROOT, venv)
    run([uv, 'venv', '--python', sys.executable, venv])
    # Some versions of uv split the value of --excludes at spaces, so the path of this folder must not be part of it.
    run([uv, 'pip', 'install', '--python', python, '-r', 'import/requirements.txt',
         '--excludes', 'import/excludes.txt'], cwd=ROOT)
    configure_unity_exports(python)
    write_text(venv/MARKER, stamp)
    return python


def install_spine(node, npm):
    folder = ROOT/'import/node_modules'
    stamp = files_stamp([ROOT/'import/package.json', ROOT/'import/package-lock.json'])
    if is_complete(folder, stamp):
        return
    print('Installing Spine reader', flush=True)
    (folder/MARKER).unlink(missing_ok=True)
    run([node, npm, 'ci', '--prefix', ROOT/'import', '--no-audit', '--no-fund'])
    write_text(folder/MARKER, stamp)


def files_stamp(paths):
    # Git may check out either kind of line ending.
    return hashlib.sha256(b'\0'.join(path.read_bytes().replace(b'\r\n', b'\n') for path in paths)).hexdigest()


def check_reader_closed():
    """Windows cannot replace a running application. Say so before the import, not after it."""
    application = ROOT/'app/StoryViewer.dll'
    if WINDOWS and application.is_file():
        try:
            application.open('r+b').close()
        except PermissionError:
            raise RuntimeError('The reader is still running. Close its window, then run setup again.') from None


def build_application(dotnet, python):
    """Publish in a temporary folder. Intermediate files stay out of viewer/, since a half-written one
    looks up to date to the next build."""
    print('Publishing the application', flush=True)
    with tempfile.TemporaryDirectory(dir=ROOT, prefix='.publish-', ignore_cleanup_errors=True) as folder:
        staged = Path(folder)/'app'
        run([dotnet, 'publish', ROOT/'viewer', '-c', 'Release', '--no-self-contained', '--disable-build-servers',
             '--artifacts-path', Path(folder)/'build', '-o', staged])
        if not (staged/'web/spine.js').is_file() or not (staged/'Spine-LICENSE.txt').is_file():
            raise RuntimeError('The build did not include the Spine WebGL runtime and its license.')
        run([python, '-I', ROOT/'setup/notices.py', staged/'web/notices.txt'])
        native = next(staged.glob(f'runtimes/{RID}/native/*webp.*'), None)
        if native is None:
            raise RuntimeError('The build did not include the native WebP runtime.')
        if WINDOWS:
            # Managed CPython includes Microsoft's redistributable C runtime. Copy it
            # beside WebP so the viewer also runs without a machine-wide VC install.
            for runtime in Path(sys.executable).parent.glob('vcruntime140*.dll'):
                shutil.copy2(runtime, native.parent/runtime.name)
                shutil.copy2(runtime, staged/runtime.name)
        run([dotnet, staged/'StoryViewer.dll', '--check-runtime'])
        replace_app(staged)


def replace_app(staged):
    current = ROOT/'app'
    previous = ROOT/'.backups'/('app-'+str(time.time_ns()))
    if current.exists():
        previous.parent.mkdir(exist_ok=True)
        move(current, previous)
    try:
        move(staged, current)
    except BaseException:
        if previous.exists():
            move(previous, current)
        raise
    discard(previous)


def main(argv=None):
    args = arguments(argv)
    if platform.system() not in ('Windows', 'Linux') or platform.machine().lower() not in ('x86_64', 'amd64'):
        raise RuntimeError('This installer currently supports Windows x64 and Linux x64.')
    with setup_lock(ROOT):
        if args.backups:
            recover(ROOT)
            if not offer_backups(ROOT):
                print('There are no backups of earlier libraries.', flush=True)
            return
        check_reader_closed()
        recover(ROOT)
        remove_leftovers(ROOT)
        install(args)
        remove_downloads(ROOT)
        offer_backups(ROOT)
    print('Setup complete. Start with '+('run.bat' if WINDOWS else './run.sh'), flush=True)


def arguments(argv):
    parser = argparse.ArgumentParser(description='Install the viewer and import a user-supplied Global PC installation.')
    parser.add_argument('game', nargs='?', help='Game installation, BlueArchive_Data, or Resource folder')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--skip-import', action='store_true', help='Set up tools and rebuild the application only')
    mode.add_argument('--backups', action='store_true', help='Only list the backups of earlier libraries and choose which to delete')
    mode.add_argument('--fonts-only', action='store_true', help='Import the story fonts and rebuild, keeping the existing library')
    mode.add_argument('--interactions-only', action='store_true', help='Add MemoLobbies to an existing animated lobby import')
    mode.add_argument('--battles-only', action='store_true', help='Add battle interludes to an existing library')
    mode.add_argument('--band-only', action='store_true', help='Add the Like No Tomorrow event details to an existing library')
    mode.add_argument('--menu-music-only', action='store_true', help='Add the event and minigame songs of the menu to an existing library')
    mode.add_argument('--event-lobbies-only', action='store_true', help='Add the event lobby backgrounds to an existing library')
    mode.add_argument('--frulink-only', action='store_true', help='Add the FruLink message board of Act 2 to an existing library')
    mode.add_argument('--student-info-only', action='store_true', help='Add the Student Info of MomoTalk to an existing library')
    mode.add_argument('--videos-only', action='store_true', help='Import the videos again, to add or remove languages in an existing library')
    mode.add_argument('--live2d-only', action='store_true', help='Import the animated scenes and rebuild, keeping the existing library')
    mode.add_argument('--stills-only', action='store_true', help='Draw the still pictures of the animated scenes again, keeping the existing library')
    mode.add_argument('--scripts-only', action='store_true', help='Compile the story scripts of an existing library again')
    parser.add_argument('--video-languages', metavar='LIST', help='Languages of the videos, such as "EN JP KR", or ALL. Asked for if left out')
    keys = parser.add_mutually_exclusive_group()
    keys.add_argument('--prompt-table-key', action='store_true', help='Replace the saved ExcelDB key on an encrypted import')
    keys.add_argument('--table-key', help='Override the table format key for another compatible game build')
    args = parser.parse_args(argv)
    if args.video_languages is not None:
        try:
            video_languages.parse(args.video_languages)
        except ValueError as error:
            parser.error(str(error))
    return args


def install(args):
    from importer import locate_resource, import_assets, import_live2d, import_scripts, import_stills
    if args.live2d_only and not (ROOT/'Assets/library.json').is_file():
        raise ValueError('--live2d-only requires an existing imported story library. Run the normal installer first.')
    if args.scripts_only and not (ROOT/'Assets/library.json').is_file():
        raise ValueError('--scripts-only requires an existing imported story library. Run the normal installer first.')
    if args.stills_only and not (ROOT/'Assets/library.json').is_file():
        raise ValueError('--stills-only requires an existing imported story library. Run the normal installer first.')
    source = None
    if args.fonts_only and not (ROOT/'Assets/library.json').is_file():
        raise ValueError('--fonts-only requires an existing imported story library. Run the normal installer first.')
    if args.interactions_only and not (ROOT/'Assets/live/index.json').is_file():
        raise ValueError('--interactions-only requires animated lobby assets. Run the normal installer first.')
    if args.battles_only and not (ROOT/'Assets/library.json').is_file():
        raise ValueError('--battles-only requires an existing imported story library. Run the normal installer first.')
    # Small additions, each with an option of the same name in extras.py.
    extra = next((name for name in ('band', 'menu-music', 'frulink', 'event-lobbies', 'student-info')
                  if getattr(args, name.replace('-', '_')+'_only')), None)
    if extra and not (ROOT/'Assets/library.json').is_file():
        raise ValueError(f'--{extra}-only requires an existing imported story library. Run the normal installer first.')
    if args.videos_only and not (ROOT/'Assets/library.json').is_file():
        raise ValueError('--videos-only requires an existing imported story library. Run the normal installer first.')
    if not args.skip_import:
        game = args.game or (str(ROOT/'BlueArchive') if (ROOT/'BlueArchive').exists() else
                             input('Path to your Blue Archive Global PC installation: ').strip().strip('"'))
        source = locate_resource(Path(game).expanduser())
    # Every other option leaves the videos alone.
    languages = None
    if source and (args.videos_only or not any(value for name, value in vars(args).items() if name.endswith('_only'))):
        languages = video_languages.choose(args.video_languages)
    TOOLS.mkdir(exist_ok=True)
    uv = os.environ.get('BA_SETUP_UV') or shutil.which('uv')
    if not uv:
        raise RuntimeError('Start setup with install.sh or install.bat.')
    python = install_python_packages(uv)
    install_audio_decoder(python)
    if source and not (args.fonts_only or args.interactions_only or args.stills_only):
        # Validate before publishing or modifying any existing library.
        if args.prompt_table_key:
            os.environ.pop('BA_TABLE_KEY', None)
        env = dict(os.environ, BA_RESOURCE_ROOT=str(source))
        if args.table_key:
            env['BA_TABLE_KEY'] = args.table_key
        check = f'import extract; extract.database(force_prompt={args.prompt_table_key}).close()'
        run([python, '-c', check], cwd=ROOT/'import', env=env)
    dotnet = dotnet_tool()
    node, npm = node_tool()
    os.environ['DOTNET_ROOT'] = str(dotnet.resolve().parent)
    os.environ['DOTNET_CLI_HOME'] = str(TOOLS/'dotnet-home')
    os.environ['DOTNET_SKIP_FIRST_TIME_EXPERIENCE'] = '1'
    os.environ['DOTNET_GENERATE_ASPNET_CERTIFICATE'] = 'false'
    os.environ['DOTNET_CLI_TELEMETRY_OPTOUT'] = '1'
    os.environ['NUGET_PACKAGES'] = str(TOOLS/'nuget')
    os.environ['npm_config_cache'] = str(TOOLS/'cache/npm')
    install_spine(node, npm)
    build_application(dotnet, python)
    if source:
        if args.battles_only:
            env = dict(os.environ, BA_RESOURCE_ROOT=str(source))
            if args.table_key:
                env['BA_TABLE_KEY'] = args.table_key
            run([python, ROOT/'import/battles.py', '--tables'], cwd=ROOT, env=env)
            run([dotnet, ROOT/'app/StoryViewer.dll', '--battles'], cwd=ROOT)
        elif args.videos_only or extra:
            env = dict(os.environ, BA_RESOURCE_ROOT=str(source))
            if args.table_key:
                env['BA_TABLE_KEY'] = args.table_key
            script = ['extras.py', '--'+extra] if extra else ['videos.py', '--languages', *languages]
            run([python, ROOT/'import'/script[0], *script[1:]], cwd=ROOT, env=env)
        elif args.fonts_only or args.interactions_only:
            script = 'fonts.py' if args.fonts_only else 'interactions.py'
            run([python, ROOT/'import'/script], cwd=ROOT, env=dict(os.environ, BA_RESOURCE_ROOT=str(source)))
        elif args.scripts_only:
            import_scripts(ROOT, source, python, dotnet, args.table_key)
        elif args.stills_only:
            import_stills(ROOT, source, python, node, dotnet)
        elif args.live2d_only:
            import_live2d(ROOT, source, python, node, dotnet, args.table_key)
        else:
            import_assets(ROOT, source, python, node, dotnet, args.table_key, languages)
    if (ROOT/'Assets/lobbies/index.json').is_file():
        run([python, ROOT/'import/previews.py'], cwd=ROOT)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\nSetup was stopped. Run it again to start over safely.', file=sys.stderr)
        sys.exit(130)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, StopIteration) as error:
        detail = str(error) or 'No compatible tool download was found for this platform.'
        print(f'Setup failed: {detail}', file=sys.stderr)
        sys.exit(1)
