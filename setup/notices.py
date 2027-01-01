"""Build the offline notices from the source notice and installed wheel licenses."""
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
import sys

# Only inspect known importer dependencies. Do not publish unrelated local packages.
SUPPORT = ('archspec', 'astc-encoder-py', 'attrs', 'brotli', 'etcpak', 'fsspec',
           'lz4', 'pillow', 'texture2ddecoder', 'tpk-ar')


def build(destination):
    source = Path(__file__).resolve().parents[1]/'NOTICE'
    sections = [source.read_text(encoding='utf-8').rstrip()]
    for name in SUPPORT:
        try:
            package = distribution(name)
        except PackageNotFoundError:
            continue
        for entry in sorted(package.files or (), key=str):
            if not entry.name.upper().startswith(('LICENSE', 'COPYING')):
                continue
            text = entry.read_text(encoding='utf-8').strip()
            sections.append(f'{name} {package.version} ({entry})\n\n{text}')
    destination.write_text('\n\n\n'.join(sections) + '\n', encoding='utf-8')


if __name__ == '__main__':
    build(Path(sys.argv[1]))
