"""Lexical helpers for rewriting SPARQL query text safely: what is query
code and what is opaque (IRIs, strings, comments), and where a variable
name ends. Shared by the status-query runner (spo.relations.templates) and
the declaration compiler (spo.relations.declare)."""

from __future__ import annotations

import re

# Characters that cannot occur in a SPARQL IRIREF (SPARQL 1.1 grammar [139]).
IRI_UNSAFE = re.compile(r'[<>"{}|^`\\\x00-\x20]')
# Tokens whose text must never be rewritten: IRI refs, string literals (long
# and short forms) and comments. Everything between them is query code.
OPAQUE = re.compile(
    r'(<[^<>"{}|^`\\\x00-\x20]*>'
    r'|"""(?:[^"\\]|\\.|"(?!""))*"""'
    r"|'''(?:[^'\\]|\\.|'(?!''))*'''"
    r'|"(?:[^"\\\n]|\\.)*"'
    r"|'(?:[^'\\\n]|\\.)*'"
    r'|#[^\n]*)')
# A variable name continues with any PN_CHARS character (grammar [166]-[168]).
VAR_END = (r"(?![A-Za-z0-9_·À-ÖØ-öø-ͽ"
           r"Ϳ-῿‌-‍‿-⁀⁰-↏"
           r"Ⰰ-⿯、-퟿豈-﷏ﷰ-�])")
