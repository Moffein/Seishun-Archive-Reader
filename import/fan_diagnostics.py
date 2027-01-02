"""Summarize each compiled pack without changing the translation cache."""


def summarize(report):
    def grouped(field):
        return sum(map(len, report.get(field, {}).values()))

    def count(field):
        return len(report.get(field, ()))

    def nonzero(**values):
        return {key: value for key, value in values.items() if value}

    missing = {}
    for kind in ('Name', 'Label', 'Item', 'Profile', 'Message', 'Scenario', 'Line', 'Recap'):
        archive = report.get(f'missing{kind}Reference')
        if archive:
            missing.setdefault(archive, []).append(kind.lower())

    return {
        'compiled': dict(story=report['compiledText'], messages=report['compiledMessages'],
                         entries=report['compiledEntries'], labels=report['compiledLabels'],
                         items=report['valentineItems'], students=report['studentTexts'],
                         lines=report['lobbyLines'], recap=report['recapLines']),
        'unavailable': nonzero(groups=count('absentGroups'),
                               rows=sum(report.get('absentGroups', {}).values()),
                               messages=count('absentMessages')),
        'unmatched': nonzero(story=grouped('unresolved'), unreferenced=grouped('unreferenced'),
                             messages=count('unmatchedMessages') - count('absentMessages'),
                             profiles=count('unmatchedProfiles'), menu=grouped('excludedMenu'),
                             lines=count('unmatchedLines') + count('uncertainLines'), recap=count('unmatchedRecap'),
                             itemFields=grouped('excludedItems')),
        'rejected': nonzero(story=grouped('rejected'), messages=count('rejectedMessages'),
                            templates=count('rejectedLabels')),
        'remapped': nonzero(adaptedChoices=grouped('adaptedChoices'), story=grouped('movedRows') + grouped('neighborRows'),
                            messages=count('movedMessages'), profiles=count('movedProfiles'), lines=count('movedLines'),
                            names=grouped('movedNames'), labels=count('movedLabels'),
                            itemFields=grouped('movedItems')),
        'conversion': nonzero(warnings=count('importWarnings'), conflicts=report.get('conflicts', 0),
                              rawOnly=report.get('rawOnly', 0), unmappedMessages=report.get('unmappedMessages', 0)),
        'missingArchives': missing,
    }


def display(slug, summary):
    print(f'[{slug}] Import summary')
    sections = [('compiled', 'Compiled'), ('remapped', 'Remapped'),
                ('unavailable', 'Absent from this extract'), ('unmatched', 'Unmatched'),
                ('rejected', 'Rejected'), ('conversion', 'Source conversion')]
    names = {'adaptedChoices': 'adapted choices', 'story': 'story lines', 'entries': 'library entries', 'items': 'item records', 'students': 'student texts', 'lines': 'lobby lines',
             'recap': 'Voice Recap lines', 'rows': 'source rows', 'templates': 'UI templates', 'profiles': 'profile fields',
             'menu': 'menu fields', 'itemFields': 'item fields', 'names': 'name or club fields', 'unreferenced': 'unreferenced rows',
             'rawOnly': 'archived only', 'unmappedMessages': 'unmapped messages'}
    for key, title in sections:
        if summary[key]:
            counts = ' | '.join(f'{names.get(name, name)} {value:,}' for name, value in summary[key].items())
            print(f'  {title:<24} {counts}')
    for archive, fields in summary['missingArchives'].items():
        print(f"  Missing {', '.join(fields)} references. Restore the original "
              f"UserAssets/Translations/Imports/{archive} before the next launch.")
    print(f'  Details  UserAssets/Translations/Cache/Reports/{slug}.json', flush=True)
