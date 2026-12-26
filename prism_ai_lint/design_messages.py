"""Design contract content findings: expected section names, hints and brief-report rows. Data only.
French appears only in the heading patterns and the brief-report rows."""

from __future__ import annotations

SPEC = "https://github.com/chrysa/prism-ai-lint/blob/main/docs/user/checks.md#design-contracts"

# Section name -> heading words that satisfy it, English and French, lower case and without accents.
DESIGN_SECTIONS: dict[str, tuple[str, ...]] = {
    "UX principles": ("ux principle", "design principle", "principes ux", "principes de design", "principes d'ux"),
    "Navigation": ("navigation", "information architecture", "architecture de l'information"),
    "Responsive": ("responsive", "breakpoint", "adaptatif", "points de rupture"),
    "Accessibility": ("accessib", "a11y"),
    "Design tokens": ("token", "jeton"),
    "Components": ("component", "composant"),
    "Empty, loading and error states": ("states", "etats", "empty state", "etat vide"),
    "Interactions": ("interaction",),
    "Animation": ("animation", "motion", "mouvement"),
    "Assets": ("asset", "ressource", "icon"),
    "Licence and provenance": ("licen", "provenance", "attribution"),
    "Visual tests": ("visual test", "visual regression", "tests visuels", "test visuel", "regression visuelle"),
}

DESIGN_HINTS: dict[str, tuple[str, str]] = {
    "DESIGN_ABSENT": (
        "This project has a user interface and nothing tells agents its design rules. Add a contract or link to an "
        "inherited one; `--generate -i` proposes an outline.",
        SPEC,
    ),
    "DESIGN_SECTION_MISSING": ("Your policy ([design] sections) expects this section in the contract.", SPEC),
    "DESIGN_RULE_UNTESTED": (
        "A rule that no tool checks drifts. Static inspection cannot certify accessibility either.",
        SPEC,
    ),
    "DESIGN_CONTRADICTION": ("An agent follows the contract or the code, not both: align the two values.", SPEC),
}

DESIGN_BRIEF_FR: dict[str, tuple[str, str, str]] = {
    "DESIGN_ABSENT": ("other", "interface sans contrat de design", "écrire un DESIGN.md ou pointer vers le vôtre"),
    "DESIGN_SECTION_MISSING": ("other", "section attendue absente du DESIGN.md", "compléter le contrat"),
    "DESIGN_RULE_UNTESTED": ("other", "règle d'accessibilité sans outil qui la vérifie", "ajouter un lint ou un test"),
    "DESIGN_CONTRADICTION": ("broken", "DESIGN.md contredit les styles", "aligner le contrat et le code"),
}

DESIGN_BRIEF_EN: dict[str, tuple[str, str, str]] = {
    "DESIGN_ABSENT": ("other", "user interface without a design contract", "write a DESIGN.md or link to yours"),
    "DESIGN_SECTION_MISSING": ("other", "expected section missing from DESIGN.md", "complete the contract"),
    "DESIGN_RULE_UNTESTED": ("other", "accessibility rule that no tool checks", "add a lint rule or a test"),
    "DESIGN_CONTRADICTION": ("broken", "DESIGN.md contradicts the stylesheets", "align the contract and the code"),
}
