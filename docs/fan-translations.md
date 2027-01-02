# Fan translations

## Install a translation

1. Close Seishun Archive Reader. Use the folders below inside `UserAssets/Translations/` on the computer running the viewer. Create missing folders as needed.
2. Put **one** copy of the translation in the location for its format. Extract downloaded archives first so the listed files are directly inside those folders. Never extract one into the project folder or over the whole `Translations` folder, since it could replace the program or other packs.
3. Launch the viewer normally. It checks for changes and compiles translations before opening the library.
4. Choose **Settings → Fan translation**. The selector appears only when a pack is available. Duplicate names show the import folder in parentheses.

| What you have | Where it goes |
|---|---|
| [Native pack](#native-packs) | `Packs/<id>/manifest.json` alongside the translation files and any supplied `Reference/` and `Fonts/` folders |
| [ExcelDB Replacement](#exceldb-replacement) | `Imports/my-pack/ExcelDB.db` containing a readable SQLite database |
| [MSBA](#msba) | `Imports/msba/Mapped/` or `Imports/msba/patch_data.json.gz` |
| [Special Operation Decagrammaton](#special-operation-decagrammaton) | `Imports/decagrammaton/TL-TEXT/` beside `RAW-TEXT-JP-Jp/` from the same release. `RAW-TEXT-GL-En/` is optional. |

A selected pack supplies its own official fallback language. Missing or incompatible text uses that fallback, then English where available. Choose **Off** to restore your saved **Story text** language. Voice selection stays independent.

## Update, troubleshoot or remove a pack

- **Update a community translation.** Replace its source files in the same folder while the viewer is closed. See [automatic updates](#automatic-community-updates) before replacing a source for the first time.
- **No selector or missing lines.** Check the startup console, then [read the import summary](#reading-the-import-summary). Check for an extra folder level added by the archive tool. A failed first compile has no successful report yet.
- **Force a rebuild.** From the project root, run `.\scripts\import-translations.bat` on Windows or `./scripts/import-translations.sh` on Linux. This recompiles installed packs, including edits that retained file sizes and timestamps. Source conversion still uses its own change check.
- **Remove a translation.** Move its automatic source out of `Imports/` first, then move its folder out of `Packs/`. Keep an independent copy of both, including any matching ZIP. The next startup prunes the generated cache. Moving only the source leaves the installed pack available.
- **Restore a previous release.** Close the viewer and keep a copy of the current files. Move the newer automatic source out of `Imports/` to prevent reinstallation. Restore the pack and any matching ZIP from the same release in `Backups/`, preserving their relative paths. Force a rebuild.

The standard installation checks `Assets/` at startup. When using a different assets directory, the viewer still verifies cached translations against the selected library. It skips automatic compilation.

### Reading the import summary

Each rebuilt pack prints a summary. Unchanged packs skip this output.
Open `UserAssets/Translations/Cache/Reports/<id>.json` for the last successful
compile. The summary is followed by detailed identifiers and row numbers.

- Compiled counts the text and records emitted by the viewer.
- Remapped counts source fields matched at a different ID or line before
  final validation. See movedRows, neighborRows, movedMessages, movedProfiles,
  movedLines, movedNames, movedLabels and movedItems.
- Absent groups are Decagrammaton scripts missing from the installed extract.
  Their source rows may include commands. For every format, absent messages
  include students without an installed thread and likely additions to existing
  threads. The latter require consecutive missing IDs after the last installed
  message and a later relationship story in the pack than in the extract.
  Gaps inside a thread remain unmatched. The report lists unavailable messages
  in absentMessages and retains them in unmatchedMessages for compatibility.
  The summary counts them only once, under unavailable. This classification
  does not affect matching or retries on later game updates.
- Unmatched covers fields without a safe match. Some source tables contain
  unused rows, so these counts do not measure visible gaps.
- Rejected covers missing or incompatible output rows and invalid UI placeholders.
  See rejected, rejectedMessages and rejectedLabels for the affected keys.
- Source conversion counts come from Reference/conversion.json or
  Reference/import-warnings.json. Raw-only records remain in the source archive.

These categories describe different stages. Do not add them to estimate
coverage. If an archive is missing, restore the original ZIP for that pack
under Imports with its original name. Unverified fields use official text.

### Automatic community updates

The first startup without a saved source marker records the current source for each existing
community pack. Launch once with the old source present before replacing it.
For later releases, replace the contents of the same source folder in Imports
while Seishun Archive Reader is closed. Remove obsolete files from that source folder.
Keep the folder name and branch suffix unchanged to retain the same pack ID.

Startup checks the selected MSBA JSON files or gzip, the ExcelDB database,
and each Decagrammaton translation branch with its Japanese and optional
English references. A changed source triggers a fresh conversion and compile.
The previous pack, cache, report and any replaced ExcelDB archive are kept
under UserAssets/Translations/Backups. Budget space for both versions.
The manifest and Fonts folder carry forward. Local TOML edits remain in the
backup and are not merged. Keep a separate native pack for independent edits.

Failed updates leave the previous release installed and retry at startup.
Moving the source out of Imports leaves the installed pack available.
Native packs, manual ExcelDB baseline comparisons and MSBA conversions with
a custom reference archive stay under manual control.

### Interrupted updates

The updater records each pending publication in `.pending/<id>.json` before moving the pack, optional ZIP, report and cache. Startup restores an interrupted release before pruning caches. If a file is locked, the affected pack stays hidden while its record exists. Close any program holding the file and launch again. Keep the record and backup together until recovery finishes. Backups are retained until you remove them.

### When the viewer falls back

The importer tracks pack files, source ZIPs, game tables, compiler changes and the generated scenes and MomoTalk threads a pack uses. Packs with speaker or club overrides also depend on the full set of numeric scenes. Restoring a missing file can trigger a retry. A file with a new date but the same content does not recompile a pack. After a viewer update, packs recompile only if the code that compiles them changed. The viewer verifies library inputs at startup and each scene or thread when requested.

Story overlays require matching dialogue, step type, speaker, name, club, branch, retry and caption data. A different background alone is harmless. The compiler checks a MomoTalk thread against the complete serialized conversation. If the console reports that a scene or thread differs from the current import, rebuild the game library from a consistent extract before recompiling the pack. Rebuilding the translation alone cannot repair mismatched game data.

## Native packs

For a pack named `example`, save this manifest as `Packs/example/manifest.json`.

```json
{
  "formatVersion": 1,
  "id": "example",
  "name": "Example translation",
  "language": "en",
  "fallback": "en"
}
```

The ID must match the folder name. Use 1–64 lowercase ASCII letters, digits, hyphens or underscores, starting with a letter or digit. Choose `en`, `ja`, `ko`, `th` or `zh-TW` for the fallback. The translation language can differ.

Include at least one translation table. For example, `Packs/example/ScenarioScript/1000006.toml` can replace raw line 33 of group 1000006.

```toml
[translation]
1000006-33 = "Hello. This is Rikuhachima from Problem Solver 68."
```

Each UTF-8 scenario file uses the original group number. Count raw lines from one, including commands. Supply only display text. Keep choice tags where possible. You can reorder uniquely numbered choices. Move each tag with its answer because playback and saved answers follow the branch ID. You may leave out `[USERNAME]`, but not use it more often than the English or Japanese source does. The translator controls inline pauses. See [MomoTalk](#momotalk) for a pack containing only messages or profiles.

### Choice counts in all pack formats

For ordinary story choices, the reader keeps each translated answer with a
recognized branch ID. If the number of choices differs, extra or unknown IDs
use the first branch in the installed prompt’s display order. A plain line
without markers becomes one button for that branch. The reader still waits
for a selection. Several buttons may lead to the same reaction.

The report lists affected group and raw line numbers under `adaptedChoices`.
Equal-count ID mismatches, quizzes, retry loops and MomoTalk replies do not
use this fallback. Missing translated choices in an older save retain their
original branch and can use the official answer text in the log.

### Keeping native scenarios compatible with updates

Compile the pack against the game extract it was written for before sharing it.
Distribute the entire Reference directory alongside the TOML files. A pack with
no references assumes its row numbers match the first installed extract.

Reference/source-rows-v2.json.gz contains compact fingerprints of each covered
script's display rows, including untranslated neighbors. Reference/groups.json
keeps the original whole-script checksums. Older packs gain row references only
for scripts whose checksums still match. For a changed legacy script, compile
against the original extract to recover its references before updating.

Keep TOML keys tied to the original raw row numbers. New scripts get their own
snapshot on first compilation. For changed scripts the importer uses the ExcelDB
matcher within each group and branch. It checks Korean script text, presentation
changes and surrounding rows, then unique matches in Japanese, Thai, Traditional
Chinese and English. A moved row needs at least two agreeing languages for this
last check. Ambiguous rows use official text. Check `Cache/Reports/<id>.json` for
matched counts and unresolved original lines. Remapping never edits the TOML or
replaces existing row references. This applies to scenario dialogue only.

If startup reports a damaged reference file, that pack keeps its previous
translation and the other packs still refresh. For an ExcelDB pack, delete the
named .gz file from Reference and keep the original ZIP under Imports. The next
launch rebuilds it. For any other pack, restore the file from a backup. Deleting
it would record the current game as the original and hide earlier changes.

A failed compile leaves the previous cache intact. The viewer checks the
active library, localization tables and UI catalogs against the cache at
startup. If the checksums differ or are unavailable, library entries, shared
labels and item text fall back to official translations together. Dialogue
and MomoTalk conversations keep their individual scene checks. Unchanged
game files can still use the last successful translation after a pack edit
fails. Remove the pack folder to unload it at startup.

## ExcelDB Replacement

For automatic conversion, place a readable replacement in
UserAssets/Translations/Imports/my-pack/ExcelDB.db or Imports/my-pack.db
under the same Translations directory. Automatic conversion uses the English
column and English fallback. Nested folders contribute to the ID. Use distinct
names for variants you want to keep side by side. A matching ZIP without
a pack prevents automatic reinstallation. Replace the readable database
in place for automatic updates. The game installation is never searched for replacements.

For custom options, close the viewer. From the project root, run one of these commands.

```powershell
.\scripts\import-exceldb.bat "D:\Translations\ExcelDB.db" alice-129 --name "Alice 1.29"
.\scripts\import-exceldb.bat "UserAssets\Translations\Imports\alice-129.zip" second-copy
```

On Linux use ./scripts/import-exceldb.sh with the same arguments. For a database, supply a
readable, standalone SQLite file. The converter snapshots all ordinary tables into
`UserAssets/Translations/Imports/<id>.zip` first. You may also pass an existing version 1
replacement ZIP directly. Keep this private archive for later support and recovery.
Do not distribute it with the translation. No third-party programs are launched.

The command installs an editable pack under `UserAssets/Translations/Packs/<id>`.
The viewer compiles it on the next startup. Choose its name in Settings → Fan translation.
The manual converter requires a new ID when the destination already exists.
If conversion fails after creating the ZIP, retry with the ZIP as the input.

- --column en selects the modified text column. Other options are ja, th and zh-TW.
  Korean contains the script commands and serves as the matching reference.
- --language ru describes the actual language independently of the replaced column.
- --fallback en selects the official fallback. It defaults to the replaced column.
- --baseline PATH compares with a clean database or replacement archive from the
  same game build in the same row order. Without this option the full selected
  column is imported, including older official wording. A baseline DB is archived too.

Reference/conversion.json reports field counts, conflicts, unavailable tables and
unparsed rows. Reference/source-groups.json checks original dialogue positions,
branches and Korean source before use. A command-only edit at an existing position
does not invalidate a group. Changed or absent groups remain on disk for later review.
Keep the Reference folder with the pack. These files contain no database credentials.

Scenario text, speaker and club nameplates, and library titles are active.
ScenarioCharacterNameExcel supplies nameplates. LocalizeExcel and LocalizeEtcExcel
supply menu titles and student labels. Scripted titles are used where applicable.
The existing game data determines which episodes and students appear.
Additional TOML includes recognized MomoTalk,
student profiles, EX weapons, speaker names, localized labels, lobby and subtitle
fields where present. Dialogue ordinal keys refer to the preserved table and its
Reference key list. Other data remains in the source ZIP.

### Matching older ExcelDB replacements

Keep Reference/source-rows-v2.json.gz with the pack. Conversion creates this portable
index of source fingerprints. Older packs build it automatically from the matching
`Imports/<pack-id>.zip` on first use with changed groups. The archive must match the
original group signatures. If unavailable, only intact groups are used until the
archive is restored. Keep the original ZIP for future features.

The compiler always matches from original pack line numbers into current raw game
rows. It never rewrites the editable TOML. Unchanged groups keep their direct mapping.
Within a changed group, unique Korean script and branch matches can move. Repeated
lines require matching runs between confirmed anchors or a confirmed anchor and
a group boundary. Known camera and caption presentation changes may be ignored
when dialogue is identical. No fuzzy substitution is made for changed wording.
For all fan translation formats, the installed scene supplies the caption layout.
The translation supplies every inline [wa:milliseconds] pause, including its
position and duration. Omit the tags for no inline pauses. Values must be whole
milliseconds from 0 through 60000. Invalid pauses reject that translation row.
Separate script waits, animation commands and voice files are unchanged.
Literal leading hash characters are allowed in ordinary text.

`Cache/Reports/<pack-id>.json` records counts for intact, same-position, relocated,
contextual and presentation matches before compiler validation. The unresolved
list uses original pack line numbers. The rejected list uses current game line
numbers. Both use one-based raw positions, including command-only rows.
compiledText counts applied text only, excluding nameplate-only overrides.
For all pack formats, the compiler ignores redundant name fragments in blank
caption slots when the same sequence already displays the matching text.
These fragments count as neither applied nor rejected. Spelling differences
remain in the rejection report.
Unresolved entries stay in the pack for later builds and fall back to official text.

### Multilingual fallback

After Korean matching, the compiler checks exact nonblank text in the other
official columns. The manifest column identifies the replaced column and is
excluded regardless of the display language or fallback setting. A missing
or unknown column disables this pass. Each reference must be unique on both
sides within the same group and branch. A single language must agree with
the original position. Relocation requires at least two languages. Conflicting
targets, competing claims and previously assigned rows are left alone.

Existing packs with a matching Imports ZIP upgrade their row index on demand.
Without that ZIP the original source-rows.json.gz still supports Korean matching.
The new index stores text fingerprints. Keep the upgraded
index when moving a pack. Cache reports use fallback:ja, fallback:ja+th and
similar keys for candidates before choice and placeholder validation.

## MSBA

Use only the translation data. No external mod executable is needed. To convert a
local checkout, close the viewer and run one of the following from the project root.

```powershell
.\scripts\import-msba.bat "D:\Translations\MSBATranslator\Translation"
```

```sh
./scripts/import-msba.sh "/path/to/MSBATranslator/Translation"
```

The source may be the repository folder, Translation, Mapped, or patch_data.json.gz.
Mapped takes precedence when both are present. For automatic setup, place Mapped
or patch_data.json.gz in UserAssets/Translations/Imports/msba/.
The default pack ID is msba, the language is ru and fallback is en. An optional
second argument selects another pack ID. Use --name, --language and --fallback
to customize it. The viewer compiles the pack at startup. Select MSBA in Settings
under Fan translation. Replace the same source for automatic updates. Remove both the automatic input folder and pack to uninstall.

MSBA supplies translations by original zero-based raw script position. It does
not include the untranslated scripts. When possible, supply --reference with a
version 1 ZIP from the matching game build. Otherwise the first conversion assumes
the installed .import is the matching source. Position alone cannot establish
semantic equivalence across versions. Future updates use the stored fingerprints.
Reference/conversion.json lists unmatched addresses, which fall back to official text.

Scenario text, speaker names, affiliations and library titles use the existing
viewer overlays. Other translated tables are stored for future support. MomoTalk
message IDs are joined to the installed student table. Unmatched messages are
kept in Reference/unmapped-messages.json. MSBA lobby and voice keys are preserved
in the original composite ID format.

## Special Operation Decagrammaton

Place sibling folders TL-TEXT and RAW-TEXT-JP-Jp from the same release under
`UserAssets/Translations/Imports/decagrammaton/`. RAW-TEXT-GL-En is optional
and enables exact English fallback for changed Japanese rows. Add it alongside
the two original folders to attach it to an existing pack at startup. The
first matching snapshot is saved in Reference/english.json. For an automatic update, replace the translation and its matching references together. Start the viewer and select Special Operation Decagrammaton.
For regional branches, put each extracted translation folder beside the shared
references. Each branch is optional. Keep ScenarioScript directly inside it.

    UserAssets/Translations/Imports/decagrammaton/
        RAW-TEXT-JP-Jp/
        RAW-TEXT-GL-En/     (optional)
        TL-TEXT/            (English, TL-TEXT-main also works)
        TL-TEXT-pt-br/      (Brazilian Portuguese)
        TL-TEXT-ru-ru/      (Russian)

Use a language tag after TL-TEXT-, for example fr, pt-BR or zh-Hant-TW.
Each branch gets an independent pack and cache. With this layout the pack IDs
are decagrammaton, decagrammaton-pt-br and decagrammaton-ru-ru. Use only one
source per ID. The fallback is official English. Explicit Japanese translations
are eligible just like other text and still undergo script compatibility checks.

The converter skips a malformed translation file as a whole. For parseable
tables, invalid keys or values are skipped individually. No syntax repairs are
attempted. Look for importWarnings in `Cache/Reports/<pack-id>.json` or read
`Packs/<pack-id>/Reference/import-warnings.json` for the original conversion
diagnostics. A missing warnings file means no skipped input was reported.
References still need to be valid. An entirely unusable scenario folder
cannot produce a pack.
Replace the same branch and its matching references together for automatic updates.
The old snapshot is retained in Backups.

The compiler checks Japanese text at each raw scenario position, including
command rows in the numbering. It also verifies the Japanese source for
speaker, affiliation and menu overrides. A new Global import rechecks the
saved Japanese references without needing the original folders. Auxiliary
translation tables are archived in Reference/TL-TEXT for future use.

See Cache/Reports/decagrammaton.json under UserAssets/Translations.
absentGroups counts entries per missing scenario group. This can include
unreleased content and regional differences. unresolved lists unverified
positions in present groups. redundant lists shifted lines already present in
English. normalized records choice marker repairs before the
viewer checks them. commands lists ignored directives, excludedMenu
lists unverified IDs, and rejected records viewer compatibility failures.

For missing Japanese references, startup saves nearby Japanese rows from
RAW-TEXT-JP-Jp in Reference/neighbors.json. Keep the original folders in
Imports for the first launch after upgrading. Attaching references alone preserves edits. Automatic source replacement keeps them in the backup.
The compiler checks blank Global positions against nearby unoccupied dialogue
in the same group. It uses matching Japanese text or English similarity.
Repeated lines and short reactions require additional context when ambiguous.
The report's neighborRows maps source positions to destinations, including
duplicates counted under redundant. RAW-TEXT-GL-En remains optional.

## MomoTalk

The viewer uses the selected pack for student and outfit names, profile
statuses, relationship titles, incoming messages and reply choices.
Search accepts the displayed name or the original English name.
Switching packs leaves saved reply positions and sent-message history intact.

Native packs can contain MomoTalk text alone. Use UTF-8 TOML with a
[translation] section in each file, alongside the usual manifest.

- `AcademyMessangerExcel/<student>.toml` uses group-message keys. Both numbers
  are unsigned IDs from the raw table, independent of the chat display index.
- LocalizeCharProfileExcel.toml uses student-StatusMessage and student-PersonalName.
  [Student Info](#student-info) reads more fields from the same file.
  LocalizeEtcExcel.toml supplies the display name including the outfit.
- LocalizeExcel.toml supplies relationship titles via AcademyFavorSchedule.

The importer checks messages, personal names, statuses and the other profile fields against official
source text independently. A matching ID needs at least one unchanged nonblank
source language. A changed message ID needs two unique languages pointing to
one destination. Conflicts and duplicate destinations fall back. Global messages
stay within the same student, group and message type. Decagrammaton uses student
and message IDs without group information. A profile field can follow a changed student ID only when the
full internal Character name (including outfit) is unique and at least two
official languages agree. The original field must still match in at least
one language. The importer records moves in movedProfiles and skips ambiguous
fields in unmatchedProfiles. Keep Reference/profile-owners-v1.json.gz with
the pack. Without an archived Character table, text-only packs learn identity
on the first verified same-ID match. This cannot recover earlier ID changes.
ExcelDB replacements need their source ZIP once for this upgrade. Outfit display names in LocalizeEtc are separate from personal names.

Keep Reference with the pack. Native packs save multilingual fingerprints in
Reference/momotalk-v1.json.gz on first use of a thread or profile field. Compile
against the intended version before sharing. MSBA uses the supplied reference
ZIP or the installed tables at conversion. Old reference ZIPs without profile
text cannot verify those fields. Existing MSBA packs without a saved index use
the first installed extract after upgrading. This cannot detect earlier drift.

ExcelDB uses the source archive, excluding the edited language. Existing packs
need `Imports/<id>.zip` once to create the index. Decagrammaton uses the existing
momo-japanese.json and optional momo-english.json from RAW-TEXT-JP-Jp and
RAW-TEXT-GL-En. Keep both available on first import for changed ID recovery.
The English profile lookup pairs each Jp field with its En counterpart.
Existing packs fill in missing profile references once when the English
companion folder is present. Saved chat and profile values are preserved.
Japanese-only packs continue to work without the companion folder.

`Cache/Reports/<id>.json` lists compiledMessages, unmatchedMessages,
rejectedMessages and, when applicable, unmatchedProfiles and movedMessages.
Missing matches are retried against future extracts without editing the TOML.

### Speaker, club and student name references

All formats use the same checks for speaker names, club labels and character
display names (including outfits). Keep Reference/names-v1.json.gz with the
pack. The index stores hashes of official text and available character links.
A club must match both its original club text and the speaker it belongs to.
A changed ID requires a unique model or character link and at least two
matching official languages. The importer never splits the outfit from the name.
Rejected IDs appear in excludedMenu and successful remaps in movedNames.

ExcelDB excludes the edited language. Older ExcelDB packs need their preserved
source ZIP once. MSBA can use a new Global reference ZIP with name tables.
Native packs and MSBA packs without name references start with the installed
extract, so changes before that point cannot be detected. Decagrammaton uses
its saved Japanese text. Keep RAW-TEXT-JP-Jp and optional RAW-TEXT-GL-En beside
TL-TEXT for one startup to supply club-only speaker references and additional
English evidence. Where the source lacks model or character IDs, a matching
original ID and source text establish the first Global identity.

## MemoLobby subtitles

Standalone MemoLobbies and relationship stories use the same translated
ScenarioScript captions. Standalone playback follows the first answer when
the story branches. It uses the existing pack fallback for missing rows.

Open the MemoLobby controls and use Settings beside Text to change the pack
or official text language. The current caption refreshes in place and future
taps use the new text. Voice language is independent. Switching text does
not replay the intro or reset the tap sequence.

Run `node tests/memo-translations.cjs` from the repository root to test
opening lines, taps, caption refresh, fallback and overlapping requests.
Voice subtitle tables remain separate from the timed relationship captions.

## Shared UI labels

Use LocalizeExcel.toml with the unsigned localization ID followed by -Text.
The compiler joins these overrides to the same keys used by the official
library and the game section of import/ui-labels.json. Symbolic keys use
the game hash. Numeric keys, including Reply, use official multilingual
fingerprints in import/ui-references.json. The existing ID needs one matching
language. A move needs two languages unique in both full tables and no
conflicting votes. Unresolved keys emit a warning and are omitted.
When adding a numeric key, record each nonblank language with
fingerprint from import/fan_translations/files.py and list languages repeated elsewhere in Localize
under repeated. Keep the single {0} in numbered chapter and episode labels
and the relationship invitation. Empty or malformed templates fall back
to the selected official language and then English.

The library loads entries and shared labels together when changing packs.
Verify the MomoTalk invitation on an unread relationship story. Completed
stories instead show Replay followed by the episode title.

### Valentine NPCs and event chapter headings

Valentine meetups without a student profile use the first named speaker in
that scene. The same verified speaker override supplies the name in dialogue,
the episode list, sorting and search. If the override is absent, the list
uses the official language variant and then the English name.

Ordinary chapter numbers, game titles and Wakamo encounters use existing
game labels or episode titles. For the seven headings without a standalone
game label, add an optional UTF-8 file at
`UserAssets/Translations/Packs/<id>/EventHeadings.toml`. All formats use
the same keys. Keep the keys unchanged and translate the values on the right.

```toml
[translation]
"Like No Tomorrow" = "Like No Tomorrow"
"Daily Stories" = "Daily Stories"
"Training Events" = "Training Events"
"Character Events" = "Character Events"
"Endings" = "Endings"
"Hi-Lo Ha-Lo" = "Hi-Lo Ha-Lo"
"The Justice Task Force's Perpetual Summer Vacation" = "The Justice Task Force's Perpetual Summer Vacation"
```

Omit any line you want to leave at its default. The viewer combines the
band title and section name, and adds the localized chapter number to the
Summer Sky's Promise subtitle. Leave those separators and numbers out of
the values. Unknown keys fail that pack's compilation. Automatic community
updates carry this file forward alongside the manifest and fonts.

### Like No Tomorrow

Stat names and replay headings use the same Localize translations as other game labels.
A native pack can supply `3717443816-Text` in `LocalizeExcel.toml` for the Sense stat
on builds where that ID appears in `Assets/scenes/band.json`. Keep the original unsigned
ID in the pack. Other headings with the same wording can have separate IDs.
Character events use the student's display name. Amounts and unlock conditions
always come from the game. Older libraries without the optional catalog still list
the stories.

### FruLink

The message board of Act 2 uses the same Localize translations. Account names, handles,
posts and the board's own title and description each have their own ID, so a pack can
translate any of them. Everything else stays official. A native pack can supply
`<id>-Text` in `LocalizeExcel.toml` for the IDs under `labels` in
`Assets/scenes/frulink.json`. Line breaks are kept, and markup is shown as plain text.
Pictures in posts follow the pack's official fallback language.

### Student Info

The Student Info popup of MomoTalk uses the same profile table. A native pack can supply these
fields as `<student>-<field>` in `LocalizeCharProfileExcel.toml`.

- FullName, ClubNameForGacha, SchoolYear, CharacterAge, Birthday, Height and Hobby
- WeaponName and WeaponDesc for the exclusive weapon
- ProfileIntroduction for the introduction

Use the student ID including the outfit. A few students have a second profile for after a certain
story, under an ID of its own. The IDs are the keys of `profiles` in `Assets/scenes/students.json`.
CharHeight, the game's own name for Height, works as well.

Unique Items use `<id>-Name` and `<id>-Description` in `LocalizeEtcExcel.toml`, with the item's `id` in the
same file. Headings and school names use `<id>-Text` in `LocalizeExcel.toml` for the IDs under `labels`.
The names of designers, illustrators and voice actors stay official.

What students say when they are clicked comes from `CharacterDialogExcel.toml`, with
`<student>-<DisplayOrder>-<number>` as key. The number counts rows with the same order, and is 1 for
most. The keys are the `id` values in `Assets/scenes/student-lines.json`. A line can have several parts
with a key each.

```toml
[translation]
10042-100-1 = "Tell me if I can help."
```

- MSBA counts the rows of each group. The first extract that has a group supplies its references, if both
  have the same number of rows. Otherwise the group is listed in uncertainLines and stays official.
- ExcelDB Replacement packs take the references from their ZIP, including packs installed earlier.
- Decagrammaton needs the same student in RAW-TEXT-JP-Jp.

A row keeps its translation while one official language is unchanged. A row with a new key needs two
languages that are unique to the student and the lobby. Keep Reference/dialogs-v1.json.gz with the pack.
The same table has lines for other places, such as the cafe, which the viewer does not use.

The Voice Recap has texts of its own in `CharacterDialogSubtitleExcel.toml` (Normal and Event) and
`CharacterVoiceSubtitleExcel.toml` (Combat, growth and relationship). The keys are the `id` values of the
parts in `Assets/scenes/student-voices.json`. Names of lines and tabs use `<id>-Text` in `LocalizeExcel.toml`
for the IDs under `labels`.

```toml
[translation]
10042_0020 = "Nice to meet you."
```

- MSBA uses the same keys. Lines start from the first extract that has them, unless the pack was converted
  with a reference ZIP.
- ExcelDB Replacement packs take the references from their ZIP, including packs installed earlier.
- Decagrammaton names a line `<student>-<CVGroup>-<number>`, and needs the same student in RAW-TEXT-JP-Jp.

These lines keep their translation while one official language has the same letters and digits. Line breaks,
punctuation and readings in parentheses may change. Lines never move to another key. The report counts them as
recapLines and lists changed ones in unmatchedRecap. Keep Reference/subtitles-v1.json.gz with the pack.

Each field is checked and falls back by itself, like statuses. Fields equal to the official text of
the fallback language are left out of the cache. The report counts the rest as studentTexts and lists
fields without a match in unmatchedProfiles, unless the student is not in the game yet.

Packs from before this popup have no saved references for these fields. ExcelDB packs need
`Imports/<id>.zip` once more to add them. MSBA packs start from the installed extract, which cannot
detect earlier changes, even if they were converted with a reference ZIP. Convert those again for
stronger evidence. Saved references for messages, statuses and names are kept. ExcelDB packs
include ClubNameForGacha only when converted again.

### Library descriptions, Field Missions and Valentine rewards

Volume and chapter descriptions come from LocalizeExcel.toml through the
same volume, chapter and task keys used by the official library. Field Mission
titles and optional descriptions use the shared game labels. A language
change waits for the library before redrawing the objective in progress.

For Valentine rewards, LocalizeEtcExcel.toml accepts `<id>-Name` and
`<id>-Description` independently. Use the unsigned localization ID, not the
reward ID. The compiler looks up each reward in scenes/valentines.json
or joins older extracts with scenes/items.json. The cache contains only
the reward overrides needed by the viewer. Read progress still controls
which chocolates are visible.

## Optional pack typography

The pack language tag determines the display language and default game font.
For example, MSBA (ru) uses the extracted Noto Sans with Cyrillic support.
The official fallback still supplies untranslated rows and artwork.

To override the default, add this field to the pack's manifest.json.

    "typography": { "font": "en", "dialogueScale": 0.95, "captionScale": 1.05 }

Each field is optional. Choose en, ja, ko, th or zh-TW for the game font.
Scales accept numbers from 0.75 to 1.25 and default to 1. Dialogue scaling
includes choices. The viewer can still shrink long lines to fit.

For a custom family place Regular.woff2 and optionally Bold.woff2 under
`UserAssets/Translations/Packs/<id>/Fonts/`. Each slot also accepts
.ttf or .otf, in that order after .woff2. Regular is required for custom
fonts. Missing glyphs fall back to game and system fonts. Use trusted fonts
licensed for your use.

## Private reference archives

The optional `import/translation_source.py` tool creates private source archives for later conversion.
It does not install a language or change playback. Use Python 3.11 with SQLite 3.37+.
Run from the project root. Choose a separate output name for each version and variant.

```powershell
.venv\Scripts\python.exe -B import\translation_source.py .import UserAssets\Translations\Imports\global.zip
.venv\Scripts\python.exe -B import\translation_source.py "D:\path\to\ExcelDB.db" UserAssets\Translations\Imports\example.zip
```

The first command uses already extracted Global tables. The second accepts a standalone
readable SQLite database. Close any writer first. Keep archives private and offline.
They can contain the whole game text and unrelated data. Do not distribute them with packs.

### Source format 1

source.json lists tables in order. For ExcelDB Replacement, Raw/N.jsonl holds every
ordinary user table at zero-based index N. Each line is an array in the listed column
order. Blobs are objects with a base64 field. Preserve integer precision when reading.
No SQL or code from the archive should ever be executed. This is a data snapshot,
excluding views, indexes, triggers and internal SQLite state. Missing tables from
older releases cannot be inferred. Unsupported virtual tables abort the snapshot.

Reference/N.jsonl contains parsed fields for supported layouts. The one-based row
points back to the raw record including all SQL identifiers. Global reference archives
contain parsed indexes for ScenarioScript, AcademyMessanger and LocalizeCharProfile, plus Localize, Character, ScenarioCharacterName and LocalizeEtc when available.
Languages are ko, ja, th, zh-TW and en. Text stays verbatim, including control tags.
Unparsed replacement rows remain in Raw. Never use a scenario index flagged
requiresReview for positional matching.

- ScenarioScript uses original group and one-based line including non-dialogue rows.
  Validate branch, original language text and surrounding context across releases.
- AcademyMessanger uses group, message, student and type.
- LocalizeCharProfile uses student ID including outfit. WeaponName and WeaponDesc
  represent the EX weapon name and Detailed Info. Never merge by weapon name.
- CharacterDialog, CharacterDialogEvent and CharacterDialogBattlePass retain text
  with category, condition and character keys in the corresponding Raw record.
  CharacterDialog also has student, costume, order, category and group.
- CharacterVoiceSubtitle and CharacterDialogSubtitle retain cue, group and cvGroup.
  Audio and lobby behavior are outside this format.
