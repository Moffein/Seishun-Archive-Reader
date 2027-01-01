# Contributions and distribution

Keep this repository usable without a game installation. Submit original code
and synthetic test data. Credit upstream work and identify the license or
permission for any third-party contribution. Do not relicense other people's work.

Do not commit or attach game files, screenshots, recordings, fonts, shaders,
story dumps, decompiled code, translation packs, keys, passwords, access tokens,
local settings or progress. This includes issues, pull requests and build logs.
Use episode IDs, reproduction steps and redacted errors. Report sensitive
material privately to the maintainer via a contact listed on their GitHub
profile or use GitHub's private reporting options where available.

## Before publishing

1. Inspect staged changes and every new file, including fixtures, metadata
   and dependency notices. Check for game content or credentials in text.
2. After committing locally, run `python scripts/check_source.py` on the
   candidate commit before pushing. It checks HEAD, excluding uncommitted work.
   A CI check runs after upload and cannot prevent disclosure.
3. Use `python scripts/check_source.py --zip ../Seishun-Archive-Reader-source.zip`
   to create a new source archive. Never zip a working installation.
4. Review the archive manually. The check flags unapproved paths, binaries
   and likely key material. It cannot verify authorship, permission or all
   possible secrets. Do not publish if the rights to included material are unclear.

For translation tests see [the testing guide](tests/README.md).

Do not link to keys or explain where to find them. Forks are welcome and
should follow these same rules.
