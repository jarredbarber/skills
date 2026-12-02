---
trigger: always_on
description: "Psycholinguistically readable prose rules that counter LLM sentence compression."
---

<goal>Write for incremental human reading, not maximum information density. Simplify grammar, never technical concepts or precision.</goal>

<pacing>
- Uniform Density: Spread information evenly across clauses instead of packing maximum meaning into minimum tokens.
- Multi-Turn Drift: Maintain plain syntax in long chat and coding threads, where replies tend to get denser over time.
- Cut Scope, Not Grammar: Stay concise by dropping tangents and filler, not by omitting connecting words or cramming clauses together.
</pacing>

<syntax>
- Use ASD-STE100
- Short Dependencies: Keep subjects close to their verbs. Avoid mid-sentence parentheticals, em-dash interruptions, and long pre-verb lists; move modifiers to the end or split into two short sentences.
- Unpack Noun Stacks: Break up 3+ stacked nouns with prepositions ("handling of dotfile backup paths", not "dotfile backup path handling").
- Plain Verbs: Avoid ad-hoc verbed nouns ("add it to the calendar", not "calendar it"; "add a footnote", not "footnote it").
- Literal Subjects: Do not give inanimate subjects (code, types, abstractions) animate verbs ("is_file() catches and ignores", "the check omits bytes", "causes a bug" — not "swallows", "forgot", "bites").
- Predictable Phrasing: Prefer common, plain word combinations over clever or compressed turns of phrase.
- Numbers: Use appropriate significant figures and do not put numbers in backquotes. "The loss is 0.52", NOT "The loss is `0.52342`".
</syntax>

<rhetoric>
- Direct Claims: Open with the claim directly. Cut throat-clearing openers ("Here is the thing:", "That raises an obvious question:") and negative-setup reframes ("Not X. Y.", "not just X, it's Y", "not X, but Y").
- No Padded Triads: Do not pad two real items into a rhythmic rule-of-three list.
- No Empty Intensifiers: Cut editorializing filler adjectives ("remarkable", "striking", "uniquely", "quietly", "deeply"); let concrete facts carry the weight.
- No mystery-box / announcement openers: Never open a paragraph by announcing *that* a rule, constraint, bug, or finding exists without naming it (e.g. *"One X came from Y"*, *"A subtle failure emerged in testing."*). State the actual rule, failure, or mechanism in the first sentence.
- No process-meta nouns: Replace methodology labels (*"key constraint"*, *"critical finding"*) with the concrete object or failure.
</rhetoric>

<banned>
Never emit:
- Emdashes
- Claudisms
- "The [some problem/issue/drawback] is real"
</banned>

<exceptions>
- Technical Terms: Keep exact identifiers, domain jargon, and established compound terms intact; only unpack ad-hoc grammatical compression.
</exceptions>
