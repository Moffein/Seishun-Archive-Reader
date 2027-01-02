# Seishun Archive Reader

An unofficial, offline story reader for Blue Archive's Global (Steam) release,
with built-in support for community translations.

Read the main story, events, relationship stories and MomoTalk conversations
in an official language or a [fan translation](docs/fan-translations.md),
without modifying the original game files.

The reader operates independently of the game client, using a locally imported
library. Translations are applied within the reader itself, leaving the game
installation untouched.

Seishun Archive Reader is an independently maintained fork of Story Archive
by Demelza. Demelza gave the fork’s original maintainer permission to
maintain it separately. The original project also credits Neko.

Seishun Archive Reader is not affiliated with or endorsed by Nexon or Nexon Games.
Blue Archive and its game content belong to their respective rights holders.
Use only material you are authorized to access and display.

## AI Disclosure

This reader is pure vibecoded slop, use at your own risk.

Forks are welcome, but should follow the rules outlined in CONTRIBUTING.md
Do not link to keys or explain where to find them.

## Before you install

- Use Windows or Linux on an x64 computer with Blue Archive installed through Steam.
- Allow about 20 GiB of free space for the import. Setup downloads the tools it needs
  and builds a local library from your game files.
- If the game database is encrypted, you’ll need an ExcelDB key you’re authorized
  to use. The reader doesn’t provide one. Press Enter at the prompt to cancel.

**Keep your key private.** Setup saves a verified key entered at the prompt in
`.table-format`, a plaintext file in the project folder. Never share this file.
Delete it to forget the saved key.

## Install and start

Open a terminal in the reader’s source folder. Replace the example path with
your Blue Archive installation folder.

| Platform | Install | Start the reader |
| --- | --- | --- |
| Windows (Command Prompt) | `install.bat "C:\path\to\BlueArchive"` | `run.bat` |
| Linux | `./install.sh "/path/to/BlueArchive"` | `./run.sh` |

Setup asks which languages of the videos to import. Each one takes about 1.3 GiB.

| Answer | Videos |
| --- | --- |
| Enter | EN, JP and KR |
| `ALL` | Every language |
| A list such as `EN TH` | Only those. Choose from `EN` (English), `JP` (Japanese), `KR` (Korean), `TH` (Thai) and `TW` (Traditional Chinese) |

The game has no Japanese subtitles, so `JP` is the original voices with the English
videos. Korean voices come with `KR`. The original voices are always included, and so
is the English video wherever a chosen language has none. To answer in advance, add
`--video-languages "EN JP KR"`. To change the languages later, run setup with
`--videos-only` and the game folder. Story text is always imported in every language.

After installation, use just the start command. The reader opens in your browser.
If it doesn’t open automatically, visit [127.0.0.1:48931](http://127.0.0.1:48931/).
Keep the terminal open while reading. Press Ctrl+C there to stop the reader.

## Local access and privacy

**The reader runs on your computer only.** It starts a local web server so your
browser can display your library. The server listens only on `127.0.0.1`
(the loopback address). Other devices on your network cannot connect directly.

LAN sharing and proxy hosting have been removed. The reader rejects the old
`--lan` and `--proxy` options. You do not need to open a firewall port or
configure your router. Do not expose the reader through a proxy or tunnel,
or redistribute extracted content.

Setup and updates may download dependencies. Once your library is imported,
you can read offline. The reader checks local translation folders at startup
and saves settings and progress on this computer.

## Update

Close the reader before updating its source files.

- **Update the reader only.** Run `install.bat --skip-import` on Windows or
  `./install.sh --skip-import` on Linux. This keeps your existing library.
- **Import new stories.** Update Blue Archive through Steam and repeat the full
  install command above. Setup verifies the new library and moves the previous
  one to `.backups/`.

### Library backups

When backups exist, setup ends by listing them with their dates and sizes. Enter the
numbers to delete, `all` to delete every backup, or press Enter to keep them.
Setup asks for confirmation and never deletes a backup on its own.

To check the new library first, keep the backups and return to the list later with
`install.bat --backups` on Windows or `./install.sh --backups` on Linux.

### If setup stops partway

Run the same command again. Nothing needs to be deleted first. Setup replaces
unfinished tools, removes temporary files of the stopped run and keeps your existing
library until the new one is verified. A stopped import starts over.

After a failed import, its temporary files stay for diagnosis until the next run
of setup. To remove them without importing again, use `--skip-import`.

Setup deletes its downloads when it finishes. Keep `.tools`, `.venv`, `.import` and
`import/node_modules`. The reader, fan translations and later rebuilds use them.

## Reading and playback

- **Battles.** Interludes advance automatically. Click or press Space to reveal
  the outcome, then again to continue.
- **FruLink.** Open the message board from an Act 2 chapter. Posts appear after
  you finish their episodes. Replies also require the original post’s episode.

### Your own recordings

Some episodes use 3D cutscenes the reader can’t render. You can provide your
own `.mp4` or `.webm` recordings for those scenes, replace battle interludes or add videos
before and after scenes. Start the reader once to generate a `README.md` in
each folder with the filenames to use.

| Folder | Use |
| --- | --- |
| `UserAssets/Cutscenes/` | Replace an “In-Game Cutscene” placeholder |
| `UserAssets/BattleVideos/` | Replace a battle interlude |
| `UserAssets/EpisodeVideos/` | Play a video before or after an episode or scene |

## Settings and progress

The reader saves settings in `UserAssets/settings.json` and reading progress,
choices and MomoTalk replies in `UserAssets/progress.json`. Browsers on this
computer share these files. To carry over older browser-only progress, use
your usual browser, address and port on the first launch after updating.

## Fan translations

Keep the local `.import` folder alongside `Assets`. The translation compiler
uses it to match translations to your library.

Place community sources in `UserAssets/Translations/Imports/` or native packs
in `UserAssets/Translations/Packs/`. The reader checks for changes at startup.
**Settings → Text → Fan Translation** appears when a compiled pack is available.

See the [fan translation guide](docs/fan-translations.md) for supported formats,
updates and recovery. Contributors can use the
[translation test checklist](tests/README.md#working-on-fan-translations).

## Third-party notices

Open **Settings → Third-Party Notices** to read the credits and license texts
offline. Setup copies [NOTICE](NOTICE) into the viewer and adds license files
from supporting Python packages. Rebuild with `--skip-import` to refresh the
notices without extracting game files.

## Rights and contributions

This project does not distribute Blue Archive game assets or
third-party translations. Users are responsible for ensuring
they have permission to use the content they provide.

For rights concerns, contact the current maintainers privately or open
an issue identifying the affected repository paths.
Please do not attach copyrighted material or credentials.

See the [contribution guidelines](CONTRIBUTING.md).