#!/usr/bin/env python3
r"""Align the `=` of WarpX / AMReX ParmParse input files, block by block.

A block is a run of definitions (`prefix.name = value`) between blank lines;
comment lines inside it don't end it, other lines (`[table]`, a `{...}` table
on its own line) do. Inside a block every `=` goes one space after the longest
key:

    algo.evolve_scheme               = semi_implicit_em
    implicit_evolve.nonlinear_solver = picard
    picard.verbose                   = 0

Only the blanks before `=` and at the end of definition lines change; the
spacing after `=` is kept (at least one space), so values you lined up stay
lined up.
Lines that continue a definition (a multi-line "..." expression, a `\`
continuation, a multi-line [...] or {...}) move with it, so expressions that
were lined up under their first line stay lined up. Text inside triple-quoted
strings is never touched.

Usage:
    warpx_fmt.py < deck > formatted      (what Zed runs: stdin to stdout)
    warpx_fmt.py -i deck1 deck2 ...      (rewrite files in place)
    warpx_fmt.py --check deck ...        (exit 1 if any file would change)

Python 3.8+, standard library only.
"""

import re
import sys

# indent, key (dotted, optionally with a parser-function argument list), value
DEFINITION = re.compile(
    r"^([ \t]*)"
    r"((?:[A-Za-z_][A-Za-z0-9_\-]*\.)*[A-Za-z_][A-Za-z0-9_\-]*(?:\([^()\s]*\))?)"
    r"[ \t]*=(?!=)([ \t]*)(.*)$"
)


def format_text(text):
    crlf = "\r\n" in text
    if crlf:
        return format_text(text.replace("\r\n", "\n")).replace("\n", "\r\n")
    lines = text.split("\n")
    has_final_newline = text.endswith("\n")
    if has_final_newline:
        lines.pop()

    # 1. Classify the lines. A line that starts inside an open quote, a
    #    triple-quoted string, an open [ or {, or after a `\` continuation
    #    belongs to the definition above it ("cont").
    kinds = []        # "def", "cont", "comment" or "break"
    in_triple = []    # cont lines inside a """...""" string are left alone
    in_quote = False
    in_triple_quote = False
    depth = 0
    continued = False
    for line in lines:
        inside = in_quote or in_triple_quote or depth > 0 or continued
        in_triple.append(in_triple_quote)
        if inside:
            kinds.append("cont")
        elif DEFINITION.match(line):
            kinds.append("def")
        elif line.lstrip().startswith("#"):
            kinds.append("comment")
        else:
            kinds.append("break")

        # Track quotes and brackets to the end of the line (comments excluded)
        i = 0
        while i < len(line):
            if in_triple_quote:
                if line.startswith('"""', i):
                    in_triple_quote = False
                    i += 3
                    continue
            elif in_quote:
                if line[i] == '"':
                    in_quote = False
            elif line.startswith('"""', i):
                in_triple_quote = True
                i += 3
                continue
            elif line[i] == '"':
                in_quote = True
            elif line[i] == "#":
                break
            elif line[i] in "[{":
                depth += 1
            elif line[i] in "]}":
                depth = max(0, depth - 1)
            i += 1
        stripped = line.rstrip()
        continued = (not in_quote and not in_triple_quote
                     and stripped.endswith("\\") and not stripped.lstrip().startswith("#"))

    # 2. Group definitions into blocks; cont and comment lines don't end one.
    blocks = []
    current = []
    for index, kind in enumerate(kinds):
        if kind == "def":
            current.append(index)
        elif kind == "break":
            if current:
                blocks.append(current)
            current = []
    if current:
        blocks.append(current)

    # 3. Rewrite each block, shifting continuation lines by the same amount
    #    as the value of their definition moved.
    for block in blocks:
        matches = {index: DEFINITION.match(lines[index]) for index in block}
        width = max(len(m.group(1) + m.group(2)) for m in matches.values())
        for index, m in matches.items():
            gap = m.group(3) or " "
            value = m.group(4).rstrip()
            head = (m.group(1) + m.group(2)).ljust(width) + " ="
            lines[index] = head + (gap + value if value else "")
            shift = (len(head) + len(gap)) - m.start(4)
            following = index + 1
            while following < len(lines) and kinds[following] == "cont":
                if not in_triple[following] and shift != 0:
                    line = lines[following]
                    if shift > 0:
                        line = " " * shift + line
                    else:
                        removable = len(line) - len(line.lstrip(" "))
                        line = line[min(removable, -shift):]
                    lines[following] = line
                following += 1

    return "\n".join(lines) + ("\n" if has_final_newline else "")


def main(argv):
    if not argv:
        sys.stdout.write(format_text(sys.stdin.read()))
        return 0
    if argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] not in ("-i", "--check") or len(argv) < 2:
        print("usage: warpx_fmt.py [-i | --check] [files...]  (no files: stdin to stdout)", file=sys.stderr)
        return 2
    changed = []
    for path in argv[1:]:
        with open(path, encoding="utf-8", newline="") as f:
            original = f.read()
        formatted = format_text(original)
        if formatted != original:
            changed.append(path)
            if argv[0] == "-i":
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(formatted)
    for path in changed:
        print(("reformatted " if argv[0] == "-i" else "would reformat ") + path, file=sys.stderr)
    return 1 if (argv[0] == "--check" and changed) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
