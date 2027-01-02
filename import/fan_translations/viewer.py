"""Run the offline translation compiler of the C# viewer and check its answer.

The viewer decides which text fits the installed scenes. Python never repeats those checks.
"""
import os
from pathlib import Path
import subprocess
from typing import NamedTuple

from .files import read_json, write_json


class CompiledOverlay(NamedTuple):
    overlay: dict  # Ready for the cache: scenes, chats, entries and labels
    rejected: dict  # Scenario group -> raw lines
    rejected_messages: list
    rejected_labels: dict
    adapted_choices: dict | None = None


def dotnet():
    runtime = 'dotnet-win-x64/dotnet.exe' if os.name == 'nt' else 'dotnet-linux-x64/dotnet'
    path = Path('.tools') / runtime
    return str(path) if path.is_file() else 'dotnet'


def has_lines(table):
    return isinstance(table, dict) and all(
        isinstance(item, dict) and isinstance(item.get('lines'), dict) for item in table.values())


def compile_overlay(request, folder):
    """Compile matched text. The folder holds the exchanged files and belongs to the caller."""
    source, output = folder / 'request.json', folder / 'result.json'
    write_json(source, request)
    subprocess.run([dotnet(), 'app/StoryViewer.dll', '--compile-fan', source, output], check=True)
    result = read_json(output)
    if not isinstance(result, dict):
        raise ValueError('The viewer returned an invalid translation')
    # Diagnostics belong in the report. The browser never needs them.
    compiled = CompiledOverlay(result, result.pop('rejected', {}), result.pop('rejectedMessages', []),
                               result.pop('rejectedLabels', {}), result.pop('adaptedChoices', {}))
    if (not has_lines(result.get('scenes')) or not has_lines(result.get('chats', {}))
            or not all(isinstance(result.get(field, {}), dict) for field in ('entries', 'labels'))):
        raise ValueError('The viewer returned an invalid translation')
    return compiled
