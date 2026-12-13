"""Normalize SAMTok grounded-caption phrases into SAM 3 concepts.

SAMTok discovers what is in a frame but speaks in caption phrases, not
classes: "holds a black bowl", "its striped tail", "is equipped with a
white stove". This module turns those phrases into short concept names
("bowl", "stove") that can be handed to SAM 3, deterministically and
without another model. Phrases that name a part or an attribute rather
than an object ("its striped tail", "curled up and its front paws") are
dropped. When in doubt we keep concepts separate: merging two different
objects into one concept is worse than listing both.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Words that can lead a phrase without naming the object.
_LEAD_DROP = {
    "a", "an", "the", "this", "that", "these", "those", "two", "three",
    "four", "five", "several", "numerous", "many", "some", "second",
    "first", "third", "other", "another", "larger", "large", "small",
    "holds", "holding", "is", "are", "was", "were", "equipped", "filled",
    "including", "near", "behind", "beside", "against", "part",
    "side-by-side", "up", "where", "left", "right", "curled",
}
# Possessive-led phrases name a part of something already mentioned.
_POSSESSIVE = {"its", "his", "her", "their"}
# Adjectives that describe but do not identify. Any other word before the noun is
# part of its name ("fire truck", "pendant lamp").
_ADJECTIVES = {
    "black", "white", "red", "pink", "brown", "dark", "bright", "vibrant",
    "striped", "tabby", "wooden", "leather", "vintage-style", "rustic",
    "clean", "well-lit", "uncooked", "cylindrical", "rectangular",
    "freestanding", "front", "curly", "entire", "blue", "green", "yellow",
    "gray", "grey", "purple", "silver", "golden", "beige", "blonde",
    "colorful", "tall", "short", "big", "tiny", "little", "old", "new",
    "young", "modern", "round", "square", "metal", "plastic", "ceramic",
    "empty", "open", "closed",
}
# Verbs and verbal modifiers. Listed one by one: "building" and "ring" are objects.
_VERBS = {
    "resting", "sleeping", "sitting", "standing", "lying", "laying", "hanging",
    "holding", "wearing", "matching", "including", "looking", "walking",
    "running", "playing", "eating", "leaning", "riding", "flying", "driving",
    "sits", "stands", "lies", "rests", "sleeps", "wears", "holds", "hangs",
}
# "in front of a house", "on the left side of the road": where something is, not
# what it is. Read as "near", so the object before it is kept.
_LOCATION = re.compile(
    r"\b(?:next\s+to|(?:in|on|at|to|near)\s+(?:(?:the|a)\s+)?(?:(?:left|right|far|other|very)\s+)?"
    r"(?:front|back|side|top|bottom|middle|center|edge|corner|end|left|right|rear)"
    r"(?:(?:\s+hand)?\s+(?:side|corner|edge))?\s+of)\b")
# Prepositions that start a trailing clause we can cut.
_TAIL_PREPS = {"on", "in", "near", "behind", "under", "beside", "against",
               "over", "with", "including"}
_OTHER_PREPS = {"of", "to", "at", "from", "by", "for"}
# Heads that are not objects worth labeling.
_GENERIC_HEADS = {"area", "scene", "view", "fabric", "ingredient",
                  "ingredients", "thing", "stuff", "part", "piece"}
# Containers keep their own name in "X of Y" ("bowl of food" -> bowl);
# other generic heads defer to the of-object ("piece of dough" -> dough).
_CONTAINERS = {"bowl", "box", "bag", "basket", "cup", "plate", "pot", "pan"}
# Body parts defer to the object they point at ("head resting near a
# white remote" is evidence for the remote, not a "head" concept).
_PARTS = {"head", "tail", "paw"}


@dataclass
class Concept:
    name: str
    frames_seen: int = 0
    example_phrases: list[str] = field(default_factory=list)


def _singular(word: str) -> str:
    if word.endswith("ies") and len(word) > 3:
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "xes", "sses")):
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss") and len(word) > 2:
        return word[:-1]
    return word


def _tokens(phrase: str) -> list[str]:
    return re.findall(r"[a-z][a-z\-']*", phrase.lower())


def _is_filler(token: str) -> bool:
    """A word that is not part of an object's name."""
    return (token in _LEAD_DROP or token in _ADJECTIVES or token in _VERBS
            or token in _TAIL_PREPS or token in _OTHER_PREPS or token in _POSSESSIVE
            or token.endswith("'s"))


def _name_words(tokens: list[str]) -> list[str]:
    """The noun and its modifiers: the last unbroken run of words that are not filler."""
    end = len(tokens)
    while end and _is_filler(tokens[end - 1]):
        end -= 1
    start = end
    while start and not _is_filler(tokens[start - 1]):
        start -= 1
    return tokens[start:end]


def _segment_concept(tokens: list[str]) -> str | None:
    if not tokens or tokens[0] in _POSSESSIVE:
        return None
    # "X of Y": generic heads defer to Y, containers keep X.
    if "of" in tokens:
        head = _name_words(tokens[: tokens.index("of")])
        if head and _singular(head[-1]) in _CONTAINERS:
            return " ".join(head[:-1] + [_singular(head[-1])])
        tokens = tokens[tokens.index("of") + 1:]
    # Cut trailing prepositional clause, unless the object is inside it
    # ("filled with bright oranges", "equipped with a white stove").
    for i, tok in enumerate(tokens):
        if tok in _TAIL_PREPS and i > 0:
            before = _name_words(tokens[:i])
            if before and _singular(before[-1]) not in _GENERIC_HEADS \
                    and before[-1] not in _PARTS:
                tokens = tokens[:i]
            else:
                tokens = tokens[i + 1:]
            break
    if tokens and tokens[0] in _POSSESSIVE:
        return None
    words = _name_words(tokens)
    if not words:
        return None
    # "stove top" is a stove; the compound modifier carries the object.
    if words[-1] == "top" and len(words) > 1:
        words = words[:-1]
    head = _singular(words[-1])
    if head in _GENERIC_HEADS:
        return None
    return " ".join(words[:-1] + [head])


def phrase_concepts(phrase: str) -> list[str]:
    """Concepts named by one caption phrase (usually zero or one)."""
    concepts: list[str] = []
    # "hanging pots and pans" names two objects.
    for segment in re.split(r"\band\b", _LOCATION.sub(" near ", phrase.lower())):
        concept = _segment_concept(_tokens(segment))
        if concept and concept not in concepts:
            concepts.append(concept)
    return concepts


def aggregate_discoveries(frames: list[list[str]]) -> list[Concept]:
    """Aggregate per-frame phrases into concepts ranked by frame frequency.

    ``frames`` is one list of caption phrases per sampled frame. A concept
    seen in a single frame is kept but ranked last: the caller decides the
    cut, we only report the evidence.
    """
    by_name: dict[str, Concept] = {}
    for phrases in frames:
        seen_this_frame: set[str] = set()
        for phrase in phrases:
            for name in phrase_concepts(phrase):
                concept = by_name.setdefault(name, Concept(name=name))
                if name not in seen_this_frame:
                    concept.frames_seen += 1
                    seen_this_frame.add(name)
                if phrase not in concept.example_phrases \
                        and len(concept.example_phrases) < 3:
                    concept.example_phrases.append(phrase)
    return sorted(by_name.values(), key=lambda c: (-c.frames_seen, c.name))
