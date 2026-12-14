"""Rules mode: recommendations from keywords, with no AI model at all.

Each rule is a set of words to look for in the question and the tools that
answer that kind of question. It is simple and predictable, and it works
with nothing downloaded and nothing sent anywhere.
"""

import re

from verdantmol_api.assistant.guide import BY_ID, SystemFacts, missing

# (words or word stems to look for, tools to suggest, why they fit)
RULES: tuple[tuple[tuple[str, ...], tuple[str, ...], str], ...] = (
    (
        ("stable", "stabil", "equilibr", "converge", "settle", "drift"),
        ("rmsd", "rmsf", "rg"),
        "you asked about stability or equilibration",
    ),
    (("flexib", "loop", "mobile", "fluctuat", "rigid"), ("rmsf",), "you asked about flexibility"),
    (("unfold", "compact", "fold"), ("rg", "native", "dssp"), "you asked about folding or compactness"),
    (
        ("secondary", "helix", "helic", "sheet", "strand", "dssp"),
        ("dssp",),
        "you asked about secondary structure",
    ),
    (
        ("ligand", "bind", "pose", "pocket", "drug", "inhibitor"),
        ("prolif", "rmsd", "com", "contacts"),
        "you asked about a ligand or binding",
    ),
    (
        ("hbond", "h-bond", "hydrogen bond", "salt bridge", "stacking", "hydrophobic", "interaction"),
        ("prolif", "contacts"),
        "you asked about interactions",
    ),
    (("unbind", "dissociat", "leave", "escape"), ("com", "rmsd", "sasa"), "you asked about unbinding"),
    (("contact",), ("contacts", "native"), "you asked about contacts"),
    (
        ("torsion", "dihedral", "rotamer", "side chain", "side-chain", "sidechain"),
        ("chi", "dihedral"),
        "you asked about torsions or rotamers",
    ),
    (("ramachandran", "backbone angle", "phi", "psi"), ("rama", "phipsi"), "you asked about backbone angles"),
    (("angle",), ("angle",), "you asked about an angle"),
    (("cluster", "conformation", "states", "representative"), ("cluster",), "you asked about conformations"),
    (
        ("pka", "protonat", "titrat", "charge state", "ph "),
        ("pkatraj", "macro"),
        "you asked about protonation",
    ),
    (
        ("water", "solvat", "ion", "coordinat", "hydration"),
        ("rdf", "viewer"),
        "you asked about water or ions",
    ),
    (("dna", "rna", "nucleic"), ("rmsd", "rmsf", "cluster"), "you asked about DNA or RNA"),
    (("surface", "sasa", "buried", "exposed", "accessib"), ("sasa",), "you asked about surface exposure"),
    (("distance",), ("com", "contacts"), "you asked about distances"),
    (
        ("valence", "sanity", "broken", "prepared", "check my structure"),
        ("valence",),
        "you asked about checking a structure",
    ),
    (
        ("convert", "format", "xtc", "trr", "netcdf", "join", "concatenat", "strip"),
        ("convert",),
        "you asked about trajectory files",
    ),
    (
        ("set up", "setup", "simulate", "run a simulation", "openmm", "new simulation"),
        ("md_setup",),
        "you asked about running a simulation",
    ),
    (
        ("view", "visuali", "look at", "movie", "3d", "picture", "align"),
        ("viewer",),
        "you asked to look at the structure",
    ),
    (
        ("molecular weight", "logp", "lipinski", "druglike", "drug-like", "properties"),
        ("ligand_info", "macro"),
        "you asked about molecular properties",
    ),
    (("report", "summary", "everything", "all of", "pdf"), ("summary",), "you asked for a report"),
)

# A first look at a new run, used when no rule matches.
FIRST_LOOK = ("rmsd", "rmsf", "prolif", "dssp", "summary")

MAX_SUGGESTIONS = 4


def _hit(word: str, text: str) -> bool:
    """True when `word` starts a word in `text` ("ion" finds "ions" but not
    "interaction"); a trailing space means the whole word ("ph ")."""
    end = r"(?![a-z0-9])" if word.endswith(" ") else ""
    return re.search(r"(?<![a-z0-9])" + re.escape(word.strip()) + end, text) is not None


def recommend(question: str, facts: SystemFacts | None) -> dict:
    """Pick tools for `question` by keyword, keeping only those that fit `facts`.

    Returns:
        dict: {"answer": str, "suggestions": [{"tool", "why"}]}, the same
        shape the AI providers return.
    """
    text = re.sub(r"\s+", " ", question.lower())
    picked: list[tuple[str, str]] = []
    skipped: list[str] = []
    for words, tools, why in RULES:
        if not any(_hit(w, text) for w in words):
            continue
        for tool in tools:
            if any(t == tool for t, _ in picked):
                continue
            reason = missing(BY_ID[tool], facts)
            if reason:
                skipped.append(f"{BY_ID[tool].label} ({reason})")
                continue
            picked.append((tool, f"Suggested because {why}: {BY_ID[tool].purpose}"))
    matched = bool(picked or skipped)
    if not matched:
        for tool in FIRST_LOOK:
            if not missing(BY_ID[tool], facts):
                picked.append((tool, f"A good first look at any run: {BY_ID[tool].purpose}"))
    picked = picked[:MAX_SUGGESTIONS]

    if not matched:
        answer = (
            "I didn't recognise a specific question, so here is a standard first look at a simulation. "
            "Try naming what you want to learn, e.g. stability, ligand binding, flexibility or water."
        )
    elif picked:
        answer = "These tools match the words in your question and fit the loaded system."
    else:
        answer = "The tools that match your question don't fit the loaded system."
    if skipped:
        answer += " Not available for this system: " + "; ".join(dict.fromkeys(skipped)) + "."
    return {"answer": answer, "suggestions": [{"tool": t, "why": w} for t, w in picked]}
