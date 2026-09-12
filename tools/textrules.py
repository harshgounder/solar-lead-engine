#!/usr/bin/env python3
"""The repo's text rules, in ONE place.

Two scripts needed the same substitutions: the one that normalizes vendored
copies, and the one that generates LINKS.md. Keeping two copies meant they could
drift, and they did: LINKS.md quoted raw first lines from vendored files and
leaked the very strings the normalizer removes. One table, both callers.

What is being removed and why: this repo is read by teammates who cannot see the
private projects some files came from, so those project names must not appear.
Tool, assistant, provider and model names are removed for the same reason. The
substitutions are deliberately wordy rather than empty, so a reader sees that
something was replaced rather than a hole.
"""

import re

# (pattern, replacement, what it was) applied case-insensitively.
SUBS = [
    # private project names, every separator and case variant. The Python
    # package name matters most: it appears in tens of import statements, so a
    # rename has to be mechanical and then verified by running the copied tests.
    (r'lunar[_-]tie', 'regcore', 'a private project name'),
    (r'crvusdt', 'theproject', 'a private repo name'),
    (r'sih-2026', 'thesihproject', 'a private repo name'),
    (r'hackx-4\.0', 'theeventrepo', 'a private repo name'),
    # tool, assistant, provider and model names
    (r'opencode', 'the coding agent', 'an internal tool name'),
    (r'hermes-verify', 'verify', 'a path carrying a tool name'),
    (r'\bhermes\b', 'the lead', 'an internal assistant name'),
    (r'parallel\.ai', 'the research layer', 'a provider name'),
    (r'deepseek', 'the model', 'a model name'),
    (r'mnemosyne', 'memory', 'an internal system name'),
    (r'commandcode', 'the provider', 'a provider name'),
    (r'\bgbrain\b', 'the knowledge base', 'an internal system name'),
]

COMPILED = [(re.compile(p, re.I), r, k) for p, r, k in SUBS]

EM_DASH = re.compile('\u2014')
HOME_PATH = re.compile(r'/home/[A-Za-z0-9_.-]+')


def clean(text):
    """Apply every rule to a string. Returns (clean_text, [reasons applied])."""
    applied = []
    out = text
    for pat, repl, klass in COMPILED:
        if pat.search(out):
            n = len(pat.findall(out))
            out = pat.sub(repl, out)
            applied.append('%d %s' % (n, klass))
    if EM_DASH.search(out):
        n = len(EM_DASH.findall(out))
        # A comma plus space reads as punctuation; a bare comma can weld words.
        out = EM_DASH.sub(', ', out)
        out = out.replace(', , ', ', ')
        applied.append('%d em dash(es)' % n)
    if HOME_PATH.search(out):
        n = len(HOME_PATH.findall(out))
        out = HOME_PATH.sub('the working directory', out)
        applied.append('%d absolute home path(s)' % n)
    return out, applied


if __name__ == '__main__':
    import sys
    for line in sys.stdin:
        out, why = clean(line.rstrip('\n'))
        if why:
            print('%s   [%s]' % (out, '; '.join(why)))
        else:
            print(out)
