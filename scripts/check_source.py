"""Check a committed source tree and optionally write a source-only ZIP."""
import argparse
from io import BytesIO
from pathlib import Path, PurePosixPath
import re
import subprocess
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    '.gitignore', '.gitattributes', '.github/workflows/checks.yml',
    '.github/ISSUE_TEMPLATE/bug.md', '.github/pull_request_template.md',
    'README.md', 'CONTRIBUTING.md', 'LICENSE', 'NOTICE',
    'install.bat', 'install.sh', 'run.bat', 'run.sh',
    'viewer/StoryIndex.cjs', 'viewer/web/favicon.svg', 'UserAssets/music-videos.json', 'tests/Hashing/vectors.json',
    'import/package.json', 'import/package-lock.json', 'import/requirements.txt', 'import/excludes.txt',
    'import/ui-labels.json', 'import/ui-references.json', 'import/fan-library-inputs.txt',
}
TYPES = {
    'import': {'.py', '.mjs'},
    'viewer': {'.cs', '.csproj', '.js', '.html', '.css'},
    'setup': {'.py', '.ps1'},
    'scripts': {'.py', '.bat', '.sh'},
    'tests': {'.py', '.cs', '.csproj', '.cjs', '.md'},
    'docs': {'.md'},
}
SENSITIVE = re.compile(rb'(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])|-----BEGIN [A-Z ]*PRIVATE KEY-----', re.I)


def check_file(name, data):
    path = PurePosixPath(name)
    if (not path.parts or path.is_absolute() or '..' in path.parts or '\\' in name
            or any(part.lower() in {'node_modules', 'bin', 'obj', '.git'} for part in path.parts)
            or (name not in FILES and path.suffix not in TYPES.get(path.parts[0], set()))):
        return 'unapproved path or file type'
    try:
        data.decode('utf-8')
    except UnicodeDecodeError:
        return 'non-UTF-8 content'
    if b'\0' in data or data.startswith(b'version https://git-lfs.github.com/spec/'):
        return 'binary file or LFS pointer'
    if SENSITIVE.search(data):
        return 'possible key material'
    return None


def snapshot():
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT)

    revision = git('rev-parse', 'HEAD').decode().strip()
    records = git('ls-tree', '-rz', revision).split(b'\0')
    files = set()
    for record in filter(None, records):
        header, raw = record.split(b'\t', 1)
        if header.split()[0] not in (b'100644', b'100755'):
            raise SystemExit(f'Unexpected file mode for {raw!r}')
        files.add(raw.decode())
    data = git('archive', '--format=zip', revision + '^{tree}')
    with ZipFile(BytesIO(data)) as archive:
        names = {item.filename for item in archive.infolist() if not item.is_dir()}
        if names != files:
            raise SystemExit('Archive contents differ from committed files.')
        problems = []
        for name in sorted(names):
            reason = check_file(name, archive.read(name))
            if reason:
                problems.append(f'{name}: {reason}')
        if problems:
            raise SystemExit('\n'.join(problems))
    print(f'Checked {len(files)} files in {revision}.')
    return data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--zip', type=Path, help='Write the checked HEAD snapshot to a new file')
    args = parser.parse_args()
    contents = snapshot()
    if args.zip:
        with args.zip.open('xb') as output:
            output.write(contents)
