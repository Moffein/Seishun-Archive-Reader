"""Compare source text and adapt choice and username markup for Global."""
import re

CHOICE = re.compile(r'^\s*(\[ns\d*\])', re.I)
OPTION = re.compile(r'\[n?s(\d*)\]', re.I)


def global_choices(text, current, japanese):
    # Only adapt ordinary choices that follow the Japanese script in order.
    if not OPTION.match(current.lstrip()) or not OPTION.match(text.lstrip()):
        return text

    def markers(value):
        return [m[0].lower() for m in OPTION.finditer(value)]

    source = OPTION.findall(text)
    target = OPTION.findall(current)
    if (len(source) != len(target) or len(set(target)) != len(target)
            or markers(japanese) != markers(text)):
        return text
    # A repeated or absent JP number can stand for distinct Global branches.
    # Never renumber an explicit permutation or guess between different IDs.
    if source != target and not (len(set(source)) == 1 and source[0] in ('', target[0])
                                 and all(target)):
        return text
    global_markers = iter(OPTION.finditer(current))
    return OPTION.sub(lambda _: next(global_markers)[0], text)


def normalize(text, current, japanese=''):
    text = global_choices(text, current, japanese)
    choices = [CHOICE.match(line) for line in current.splitlines()]
    lines = text.splitlines()
    if (choices and len(choices) == len(lines) and all(choices)
            and all(line.strip() and not line.lstrip().startswith('[') for line in lines)):
        text = '\n'.join(marker[1] + ' ' + line.strip() for marker, line in zip(choices, lines))

    if (current.count('[USERNAME]') == 1 and '[USERNAME] Sensei' in current
            and (not japanese.strip() or '[USERNAME]' in japanese.upper())
            and '[USERNAME]' not in text.upper() and len(re.findall(r'\bSensei\b', text)) == 1):
        text = re.sub(r'\bSensei\b', '[USERNAME] Sensei', text)
    return text


def comparable(text):
    return re.sub(r'\W+', '', re.sub(r'\[/?log\]', '', text).casefold())


def same_japanese(reference, current):
    return reference == current or ''.join(reference.split()) == ''.join(current.split())
