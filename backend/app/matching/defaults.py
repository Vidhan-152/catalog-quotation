"""What your counter staff assume when a client leaves a detail out. Edit these to suit the business.

Defaults apply only inside a series the client named, are never applied to protection
ratings, and every assumption is shown to the user.
"""

import re

FINISH = "white"

# Switch variants a client has to ask for by name.
SWITCH_EXTRAS = {
    "without indicator": r"indicator|neon",
    "not 2-way": r"\b(?:2|two)\s*way\b",
    "not intermediate": r"intermediate",
    "not a bell push": r"bell",
    "not double pole": r"\bdp\b|double pole",
    "1 module": r"\b2\s*m\b",
}


def narrow(item, requested, options):
    """`options` are full matches. Return the narrowed list and what was assumed."""
    assumed = []
    if not requested.finish:
        kept = [o for o in options if any(f.split()[-1] == FINISH for f in o[0].fields.finish)]
        if kept and len(kept) < len(options):
            options = kept
            assumed.append(f"{FINISH} finish")
    if requested.kind == "switch":
        for label, pattern in SWITCH_EXTRAS.items():
            if re.search(pattern, item.description, re.I):
                continue
            kept = [o for o in options if not re.search(pattern, o[0].details, re.I)]
            if kept and len(kept) < len(options):
                options = kept
                assumed.append(label)
    return options, assumed
