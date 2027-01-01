# Tests

Run these examples from the repository root using the project's Python.

```powershell
.venv\Scripts\python.exe -B tests\run.py        # quick tests
.venv\Scripts\python.exe -B tests\run.py all    # also the tests below
.venv\Scripts\python.exe -B tests\run.py --list
```

On Linux use `.venv/bin/python`. Add part of a name to run matching tests, for example
`tests/run.py momotalk`.

| Group | Needs |
|---|---|
| quick | Node.js and the Python packages from the installer. No game data. |
| viewer | A built viewer in `app`. |
| library | A built viewer, `.import` and `Assets` from a full import. |
| manual | Started directly. `--list` shows what each one needs. |

Exit code 0 means everything selected passed, 1 means a test failed and 2 means a test
could not run. A missing prerequisite is never reported as a pass.

Python tests in the quick and viewer groups start in an empty folder, so a test that
depends on installed game files fails for everyone. All tests write to temporary folders.
List new test files in `tests/run.py`. The runner fails until they are.

## Browser tests

The `manual` tests that need Playwright open the running viewer in Chromium. Start `run.bat --no-browser` or
`./run.sh --no-browser` with a full import, make the `playwright` package available to Node.js, then run for example:

```powershell
node tests\smoke.cjs
```

Set `VIEWER_URL` for another address. New tests must call `isolate` from `tests/browser.cjs` before opening the viewer.
It keeps settings and progress in memory, so a test never changes `UserAssets`, and it collects page errors.

## Working on fan translations

Start with the [installation and format guide](../docs/fan-translations.md). Run commands from the repository root. The Windows and Linux launchers live in `scripts/`. They change to the project root before invoking Python, so use absolute paths for external inputs. `import-translations` forces a compile. `import-exceldb` and `import-msba` install packs and accept `--help`. Decagrammaton uses startup discovery.

| Responsibility | Where to look |
|---|---|
| Discovery and startup | `import/translation_packs.py`, `community_updates.py`, `fan_cache.py` |
| Format conversion | `import/excel_replacement.py`, `msba.py`, `decagrammaton*.py` |
| Pack validation and shared matching | `import/fan_translations/`, `scenario_matching.py` and the field-specific `fan_*.py` modules |
| Compilation and reports | `import/fan_compiler.py`, `fan_translations/viewer.py`, `fan_diagnostics.py` |
| Contracts, compiler, cache and endpoints | `viewer/FanTranslations.cs`, `FanCompiler.cs`, `FanCache.cs`, `FanEndpoints.cs` |
| Browser selection, fallback and typography | `viewer/web/settings.js`, `localization.js`, `fonts.js` |

### Regression checklist

- Work in an isolated copy. Startup may adopt sources, replace packs or prune caches. Keep generated files and private translations out of commits.
- Run the quick suite and register new tests in `tests/run.py`. Rebuild the viewer after C# or bundled web changes. Run the viewer and library groups with a matching import. The alignment fixture uses scenario 1000006 and MomoTalk thread t10000.
- When adding a compiler input, update the startup dependency check and runtime validation together. See `import/fan-library-inputs.txt` for shared library inputs. Exercise a changed, missing and restored file, then verify that unchanged startup skips compilation. C# files that cannot affect packs are listed in `Exclude` in `viewer/StoryViewer.csproj`. Any other C# change recompiles every pack once.
- For publication changes, test interruptions at every move and a locked rollback. Never delete backups as part of recovery. A pending release must stay unavailable until recovery completes.
- For matching changes, compare the same three sources across revisions using the instructions below. Check individual lines, names, messages, menus, items and reports. Equal counts can hide a wrong destination.
- For browser changes, also switch packs during dialogue and MomoTalk, switch back to official text, and check duplicate display names and font resets. Automated tests do not establish visual parity or complete glyph coverage.

### Known limits

A first import without source evidence can establish a baseline against the wrong game build. An unchanged timestamp and size can conceal an edit. Region-exclusive and ambiguous rows may remain unresolved. Treat unexpected changes in which rows match as a reason to inspect the source and reference data before accepting a new baseline.

## Comparing real translation packs

`tests/fan_baseline.py` checks that a code change leaves the converted packs alone. Run it
before and after the change with the same inputs, then compare every value.

```powershell
$packs = "D:\path\to\packs"
.venv\Scripts\python.exe -B tests\fan_baseline.py run --game . --out D:\baseline\before `
    --msba "$packs\MSBATranslator\Translation" --exceldb "$packs\TL2TJ\Arisu\ExcelDB.db" `
    --decagrammaton "$packs\Special Operation Decagrammaton"
# Repeat after the change with --out D:\baseline\after before comparing.
.venv\Scripts\python.exe -B tests\fan_baseline.py compare D:\baseline\before\first D:\baseline\after\first
```

The tool copies its inputs to a workspace inside `--out` and deletes that workspace when it
finishes. It never writes to the game data, the packs or `UserAssets`. Artwork and music
are replaced by empty files. Allow about 2 GB while it runs.

- `first` holds the caches, reports and packs of a new installation, `rebuilt` the same
  packs compiled again. The run fails if they differ.
- `measurements.json` records times, cache sizes, tool versions and input checksums. Peak
  memory is the largest single process and is only measured on Linux. Compare
  measurements from the same computer only.
- `compare` ignores key order, compression and build metadata. Add `--values` to see the
  text. It exits with 1 if anything else changed.

Results contain game text. Keep them out of the repository.
