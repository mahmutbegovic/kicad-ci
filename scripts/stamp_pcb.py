"""Replace an explicit PCB silkscreen version placeholder and title revision."""
import re

VERSION = re.compile(r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)")
PLACEHOLDER = "${PCB_VERSION}"
# Match a quoted KiCad string, including escaped characters.
TEXT = re.compile(r'(\(gr_text\s+")((?:\\.|[^"\\])*)(")')
REV = re.compile(r'(\(title_block\s+(?:(?!\n\s*\)).)*?\(rev\s+")[^"]*("\))', re.S)


def stamp(source, version):
    if version != "DEV" and not VERSION.fullmatch(version):
        raise ValueError("Invalid PCB version")
    matches = [m for m in TEXT.finditer(source) if PLACEHOLDER in m[2]]
    if len(matches) != 1 or matches[0][2].count(PLACEHOLDER) != 1:
        raise ValueError("Expected exactly one board text with the PCB_VERSION placeholder")
    match = matches[0]
    result = source[:match.start(2)] + match[2].replace(PLACEHOLDER, version) + source[match.end(2):]
    result, count = REV.subn(lambda m: m[1] + version + m[2], result)
    if count != 1:
        raise ValueError("Expected exactly one PCB title-block revision")
    return result
