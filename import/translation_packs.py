"""Refresh local translation packs against the current Global import, without rewriting Assets."""
import argparse
import subprocess
import sys
import traceback

from community_updates import RecoveryError, RefreshRunning, Updates, recover, startup_lock
import decagrammaton
import excel_replacement
from fan_cache import Game, StartupState, library_signature, prune
from fan_compiler import compile_pack
import fan_diagnostics
from fan_translations.paths import CACHE, IMPORTS, PACKS, ROOT
import msba


def attempt(label, action, *args):
    """Run one step and report whether it failed. A bad file never stops the other packs."""
    try:
        return bool(action(*args))
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f'{label}: {error}', file=sys.stderr)
    except RecoveryError:
        raise
    except Exception:
        # Usually a file with an unexpected structure. Show where it was used.
        print(f'{label}: unexpected error', file=sys.stderr)
        traceback.print_exc()
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--changed', action='store_true', help='Only rebuild stale or missing packs')
    args = parser.parse_args()
    PACKS.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    print('Checking fan translations...', flush=True)
    try:
        with startup_lock(ROOT):
            recover(ROOT)
            return refresh_packs(args)
    except RefreshRunning:
        print('Another window is already refreshing fan translations.', end=' ')
        if args.changed:
            # Not a failure. The viewer can open with the caches that are ready.
            print('Using the ones that are ready.', flush=True)
            return 0
        print('Try again when it has finished.', flush=True)
        return 1
    except RecoveryError as error:
        print(error, file=sys.stderr)
        return 1


def refresh_packs(args):
    prune()
    state = StartupState()
    # Keep the original spelling of source folders separate from normalized pack IDs.
    folders = {}
    updates = Updates(ROOT, lambda pack, cache: compile_pack(pack, folders, cache=cache))
    failures = [
        attempt('ExcelDB sources', excel_replacement.discover, folders, updates),
        attempt('Decagrammaton sources', decagrammaton.discover, IMPORTS, PACKS, folders, updates),
        attempt('MSBA sources', msba.discover, folders, updates),
    ]
    packs = [folder for folder in sorted(PACKS.iterdir()) if folder.is_dir()]
    signature = library_signature() if packs else {}
    game = Game(signature)

    def refresh(folder):
        if args.changed and state.unchanged(folder, game):
            return
        if folder.name in updates.published:
            summary, targets = updates.published[folder.name]
        else:
            summary, targets = compile_pack(folder, folders, signature)
        fan_diagnostics.display(folder.name, summary)
        # Compilation can add references to the pack, so take the snapshot last.
        state.record(folder, game, targets)

    failures += [attempt(folder.name, refresh, folder) for folder in packs]
    state.save()
    return int(any(failures))


if __name__ == '__main__':
    sys.exit(main())
