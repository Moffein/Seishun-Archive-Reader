"""Names and record shapes shared by every source format."""
from pathlib import Path
from typing import NamedTuple, TypedDict

# Column order of the game's localization tables.
LANGUAGES = ('ko', 'ja', 'th', 'zh-TW', 'en')
# Languages a pack can fall back to, in display order.
OFFICIAL = ('en', 'ja', 'ko', 'th', 'zh-TW')

# Values of "source" in manifest.json. Installed packs depend on the exact spelling.
EXCELDB = 'ExcelDB Replacement'
MSBA = 'MSBA'
DECAGRAMMATON = 'Special Operation Decagrammaton'


class Manifest(TypedDict, total=False):
    """manifest.json. Native packs have no source."""
    formatVersion: int
    id: str
    name: str
    language: str
    fallback: str
    source: str
    column: str  # The game column whose text was replaced. It is never evidence.
    changesOnly: bool
    typography: dict


class ScenarioReferences(NamedTuple):
    """Original scenario rows, to be saved once the pack has compiled."""
    path: Path  # Reference/groups.json
    checksums: dict[str, str]
    new_rows: dict | None  # A complete replacement row index, or None if unchanged.


class LabelMatches(NamedTuple):
    accepted: dict[int, str]  # Installed ID -> text
    moved: dict[int, int]  # Pack ID -> installed ID
    excluded: list[int]  # Pack IDs without a safe match
