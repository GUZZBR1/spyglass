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
    "very", "holds", "holding", "is", "are", "was", "were", "equipped", "filled",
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
    "empty", "open", "closed", "away", "together",
}
# Verbs and verbal modifiers that can come before the noun or lead a clause.
_VERBS = {
    "resting", "sleeping", "sitting", "standing", "lying", "laying", "hanging",
    "holding", "wearing", "matching", "including", "looking", "walking",
    "running", "playing", "eating", "leaning", "riding", "flying", "driving",
}
# Also plural nouns ("microphone stands"): verbs only where the grammar asks for one.
_S_VERBS = {"sits", "stands", "lies", "rests", "sleeps", "wears", "holds",
            "hangs", "jumps", "runs", "walks", "looks"}
# The ones common enough as plural nouns to need a singular subject.
_NOUN_LIKE_S_VERBS = {"stands", "rests"}
# Subjects that stand and rest; a microphone does neither.
_ANIMATE = {"man", "woman", "boy", "girl", "person", "people", "child", "dog",
            "cat", "bird", "horse", "cow", "sheep", "goat", "pig", "bear"}
_COLLECTIONS = {"set", "row", "group", "pair", "bunch", "collection", "series"}
# Compounds where "down" is the noun, not a direction.
_DOWN_NOUNS = {"goose", "eider"}
_SINGULAR_SUBJECT = {"a", "an", "the", "this", "that", "another"}
_PLURAL_LEADS = {"two", "three", "four", "five", "several", "numerous", "many", "some"}
# How something is done after an action ("jumping high"); part of the name
# otherwise ("high chair", "down jacket").
_ADVERBS = {"high", "down"}
# After a noun, a word in "ing" is what it is doing, unless it is one of these.
_ING_NOUNS = {
    "building", "ring", "earring", "ceiling", "awning", "railing", "clothing",
    "painting", "frosting", "icing", "pudding", "dumpling", "string", "wing",
    "swing", "sling", "stocking", "dressing", "topping", "seasoning", "filling",
    "crossing", "siding", "bedding", "lighting", "opening", "king",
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
class Span:
    """One extracted span with the category the extractor assigned it.

    The category is evidence, not decoration: "chicken wing" as food and
    "chicken wing" as animal are different decisions, and only the
    extractor saw the phrase in context. Dropping it forced cleanup
    rules to guess from the text alone.
    """

    text: str
    category: str | None = None


@dataclass
class Concept:
    name: str
    frames_seen: int = 0
    example_phrases: list[str] = field(default_factory=list)
    categories: dict[str, int] = field(default_factory=dict)
    aliases: list[str] = field(default_factory=list)  # original names consolidated into this one
    frame_indices: list[int] = field(default_factory=list)


def _singular(word: str) -> str:
    if word == "buses":
        return "bus"
    if word in {"bus", "glass", "grass", "lens", "series", "species"}:
        return word  # already singular; stripping s would truncate it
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


def _is_action(tokens: list[str], i: int) -> bool:
    """Whether tokens[i] says what the object is doing."""
    token = tokens[i]
    after_noun = i > 0 and not _is_filler(tokens[i - 1])
    following = tokens[i + 1] if i + 1 < len(tokens) else None
    if token.endswith("ing"):
        # Before another word it names a kind of thing ("rocking chair").
        return after_noun and token not in _ING_NOUNS and (
            following is None or _is_filler(following)
            or following in _ADVERBS or following.endswith("ly"))
    if token not in _S_VERBS:
        return False
    if i == 0:
        return following is not None
    if not after_noun or tokens[0] in _PLURAL_LEADS:
        return False
    if following is None and "of" in tokens:
        # "a set of ski jumps" ends in a noun; "one of the dogs sleeps" does not.
        return not any(word in _COLLECTIONS for word in tokens[:tokens.index("of")])
    if token in _NOUN_LIKE_S_VERBS:
        # "the microphone stands" is plural; "the man stands" is a verb.
        return tokens[0] in _SINGULAR_SUBJECT - {"the"} or tokens[i - 1] in _ANIMATE
    return True


def _without_actions(tokens: list[str]) -> list[str]:
    """Replace what an object is doing with a break, so it does not become part of its name."""
    result: list[str] = []
    for i, token in enumerate(tokens):
        previous = next((t for t in reversed(result) if t != "very"), None)
        following = tokens[i + 1] if i + 1 < len(tokens) else None
        adverb = token in _ADVERBS and previous not in _DOWN_NOUNS and (previous in _VERBS | {"is", "are"}
                                        or (previous is not None and not _is_filler(previous)
                                            and following in _TAIL_PREPS | _OTHER_PREPS))
        result.append("is" if adverb or _is_action(tokens, i) else token)  # "is" is filler
    return result


def _list_items(segment: str) -> list[list[str]]:
    """The comma-separated objects of an enumeration ("a fork, knife")."""
    items: list[list[str]] = []
    pending: list[str] = []
    for piece in segment.split(","):
        tokens = _tokens(piece)
        if not tokens:
            continue
        # A clause about the previous item, not a new one.
        if items and (tokens[0] in _VERBS | _TAIL_PREPS | _OTHER_PREPS or tokens[0] in {"curled", "where"}):
            items[-1] += tokens
            continue
        pending += tokens  # adjectives before a comma belong to what follows
        if _name_words(pending):
            items.append(pending)
            pending = []
    return items + [pending] if pending else items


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
    tokens = _without_actions(tokens)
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
    phrase = _LOCATION.sub(" near ", phrase.lower())
    # Commas separate objects only in an enumeration; otherwise they separate adjectives.
    enumeration = re.search(r"\band\b", phrase) is not None
    for segment in re.split(r"\band\b", phrase):
        for tokens in _list_items(segment) if enumeration else [_tokens(segment)]:
            concept = _segment_concept(tokens)
            if concept and concept not in concepts:
                concepts.append(concept)
    return concepts


# Explicit, validated equivalences only: qualified name -> surviving class.
# Measured 2026-12-15 on street traffic: 304/339 bus boxes duplicated a
# city-bus box at IoU>0.7 — same vehicles, two classes. That evidence covers
# "city bus" alone. A generic qualifier rule also merged "city hall" into
# "hall" (a building is not a room) and invented "urban bus"/"municipal bus"
# equivalences nobody observed, so pairs enter here one at a time, with
# evidence, like the refinements in aggregate_span_discoveries.
_EQUIVALENTS = {"city bus": "bus"}


def _merge_equivalents(concepts: list[Concept]) -> list[Concept]:
    """Fold validated equivalent names into their surviving class.

    The survivor keeps all the evidence: the union of frame indices (a
    shared frame counts once), frames_seen recomputed from that union, and
    category counts summed. Taking the larger total instead understated
    frequency and dropped the merged name's frames and categories, which
    verification and auto-selection read. Original name kept as alias.
    """
    by_name = {c.name: c for c in concepts}
    merged = []
    for concept in concepts:
        target = by_name.get(_EQUIVALENTS.get(concept.name, ""))
        if target is not None and target is not concept:
            target.frame_indices = sorted(
                set(target.frame_indices) | set(concept.frame_indices))
            if target.frame_indices:
                target.frames_seen = len(target.frame_indices)
            else:
                target.frames_seen = max(target.frames_seen, concept.frames_seen)
            for category, count in concept.categories.items():
                target.categories[category] = \
                    target.categories.get(category, 0) + count
            if concept.name not in target.aliases:
                target.aliases.append(concept.name)
            target.aliases.extend(a for a in concept.aliases if a not in target.aliases)
            for phrase in concept.example_phrases:
                if phrase not in target.example_phrases and len(target.example_phrases) < 3:
                    target.example_phrases.append(phrase)
        else:
            merged.append(concept)
    return sorted(merged, key=lambda c: (-c.frames_seen, c.name))


def aggregate_discoveries(frames: list[list[str]]) -> list[Concept]:
    """Aggregate per-frame phrases into concepts ranked by frame frequency.

    ``frames`` is one list of caption phrases per sampled frame. A concept
    seen in a single frame is kept but ranked last: the caller decides the
    cut, we only report the evidence.
    """
    # True synonyms and generic/specific person terms consolidate into one
    # class; near neighbours that train differently (car/truck,
    # person/jacket) stay separate. Deliberately short: a class list is
    # not a thesaurus, and merging distinct objects is worse than listing
    # both. Original names are preserved as aliases for audit.
    synonyms = {"man": "person", "men": "person", "woman": "person",
                "women": "person", "people": "person", "boy": "person",
                "girl": "person", "child": "person", "children": "person",
                "bike": "bicycle", "motorbike": "motorcycle",
                "sofa": "couch", "automobile": "car"}
    by_name: dict[str, Concept] = {}
    frames_of: dict[str, set[int]] = {}
    for frame, phrases in enumerate(frames):
        for phrase in phrases:
            for name in phrase_concepts(phrase):
                canonical = synonyms.get(name, name)
                concept = by_name.setdefault(canonical, Concept(name=canonical))
                if name != canonical and name not in concept.aliases:
                    concept.aliases.append(name)
                name = canonical
                frames_of.setdefault(name, set()).add(frame)
                if phrase not in concept.example_phrases \
                        and len(concept.example_phrases) < 3:
                    concept.example_phrases.append(phrase)
    for name, concept in by_name.items():
        concept.frame_indices = sorted(frames_of[name])
        concept.frames_seen = len(concept.frame_indices)
    return _merge_equivalents(list(by_name.values()))


# --- Span cleanup -------------------------------------------------------
# GLiNER 2.5 Small extracts object spans from caption phrases better than
# grammar rules do (measured 2026-12-13: precision/recall 0.79/0.79 on the
# cases the rules broke, compounds preserved). What it does not do is
# normalize: it returns "black bowl" and "striped tail". This is the small
# deterministic cleanup behind it. Every rule here is a product decision,
# not grammar: attributes do not identify a class, parts are not dataset
# objects, compounds are names and stay ("high chair", "fire truck").
_SPAN_ATTRIBUTES = {
    "black", "white", "red", "pink", "brown", "dark", "bright", "vibrant",
    "striped", "tabby", "wooden", "leather", "vintage-style", "rustic",
    "clean", "well-lit", "uncooked", "cylindrical", "rectangular",
    "freestanding", "curly", "blue", "green", "yellow", "gray", "grey",
    "purple", "silver", "golden", "beige", "blonde", "colorful", "metal",
    "plastic", "ceramic", "large", "small", "big", "tiny", "little",
    "sleek", "beautiful", "matching", "front", "left", "right",
}
_SPAN_PARTS = {
    "tail", "paw", "head", "hair", "leg", "arm", "ear", "eye", "nose",
    "mouth", "finger", "foot", "feet", "wing", "neck", "shoulder",
}
# Objects named in the plural; singularizing them names something else.
_PLURAL_OBJECTS = {"glasses", "scissors", "pants", "jeans", "shorts", "trousers"}
_SPAN_QUANTITIES = {"bunch", "piece", "slice", "handful", "group", "set", "row", "pair"}
_SPAN_LEAD = {"a", "an", "the", "this", "that", "another", "other", "two", "three", "four", "five",
              "six", "seven", "eight", "nine", "ten", "numerous",
              "several", "many", "some", "its", "his", "her", "their"}


def span_concept(span: str) -> str | None:
    """One extracted span -> one concept name, or None for parts/attributes."""
    words = [w.strip(",.") for w in span.lower().split() if w.strip(",.")]
    if "of" in words:
        # "bowl of food" is a bowl; "bunch of bananas" is bananas.
        head = [w for w in words[:words.index("of")] if w not in _SPAN_LEAD]
        if head and head[-1] in _SPAN_QUANTITIES:
            words = words[words.index("of") + 1:]
        else:
            words = words[:words.index("of")]
    # "four wheeler" is one vehicle; "four cats" is a count.
    while words and words[0] in _SPAN_LEAD:
        if len(words) > 1 and _singular(words[1]) in {"wheeler", "wheel", "door", "legged", "poster"}:
            break
        words.pop(0)
    preparation = any(w in {"fried", "grilled", "roasted", "buffalo", "baked",
                             "barbecue", "raw", "uncooked"} for w in words)
    while len(words) > 1 and words[0] in _SPAN_ATTRIBUTES:
        words.pop(0)
    if not words:
        return None
    # "wine glasses" are cups; bare "glasses" are eyewear.
    if words[-1] not in _PLURAL_OBJECTS or (words[-1] == "glasses" and len(words) > 1):
        words[-1] = _singular(words[-1])
    # "fried chicken wings" is food, not a body part; "striped tail" is a part.
    food = words[-1] in {"wing", "leg", "breast", "thigh"} and preparation
    if (words[-1] in _SPAN_PARTS and not food) or words[-1] in _SPAN_ATTRIBUTES:
        return None
    if words[-1] in {"up", "down", "out", "off"} and len(words) > 1:
        return None  # phrasal verb span ("curled up"), not an object
    if len(words) == 1 and words[0].endswith("ing") and words[0] not in _ING_NOUNS:
        return None  # a verb span ("sleeping"), not an object
    return " ".join(words)


def _truncated(name: str) -> bool:
    """Caption cut mid-word ("double-decker bu"): a final fragment of at
    most two letters that is not a real short noun."""
    last = name.split()[-1]
    return len(last) <= 2 and last not in {"tv", "bus", "egg", "hat", "cat", "dog", "cup", "box", "bed", "key", "toy", "bag", "car"}


def aggregate_span_discoveries(frames: list[list[Span | str]]) -> list[Concept]:
    """Aggregate per-frame extracted spans, ranked by frame frequency.

    When the same head appears bare and as a compound ("stove" and
    "stove top"), the compound wins: it is the more specific name, and it
    keeps the evidence gathered under the bare one.
    """
    # True synonyms and generic/specific person terms consolidate into one
    # class; near neighbours that train differently (car/truck,
    # person/jacket) stay separate. Deliberately short: a class list is
    # not a thesaurus, and merging distinct objects is worse than listing
    # both. Original names are preserved as aliases for audit.
    synonyms = {"man": "person", "men": "person", "woman": "person",
                "women": "person", "people": "person", "boy": "person",
                "girl": "person", "child": "person", "children": "person",
                "bike": "bicycle", "motorbike": "motorcycle",
                "sofa": "couch", "automobile": "car"}
    by_name: dict[str, Concept] = {}
    frames_of: dict[str, set[int]] = {}
    for frame, spans in enumerate(frames):
        for raw in spans:
            span = raw.text if isinstance(raw, Span) else raw
            category = raw.category if isinstance(raw, Span) else None
            name = span_concept(span)
            if not name or _truncated(name):
                continue
            canonical = synonyms.get(name, name)
            concept = by_name.setdefault(canonical, Concept(name=canonical))
            if name != canonical and name not in concept.aliases:
                concept.aliases.append(name)
            name = canonical
            if category:
                concept.categories[category] = \
                    concept.categories.get(category, 0) + 1
            frames_of.setdefault(name, set()).add(frame)
            if span not in concept.example_phrases \
                    and len(concept.example_phrases) < 3:
                concept.example_phrases.append(span)
    # Only explicit refinements suppress the bare name: "coffee" and
    # "coffee table" are different objects, "stove" and "stove top" are not.
    refinements = {"stove": "stove top"}
    for bare, refined in refinements.items():
        if bare not in by_name or refined not in by_name:
            continue
        dropped, concept = by_name.pop(bare), by_name[refined]
        frames_of[refined] |= frames_of[bare]
        for category, count in dropped.categories.items():
            concept.categories[category] = \
                concept.categories.get(category, 0) + count
        concept.example_phrases = list(dict.fromkeys(
            concept.example_phrases + dropped.example_phrases))[:3]
    for name, concept in by_name.items():
        concept.frame_indices = sorted(frames_of[name])
        concept.frames_seen = len(concept.frame_indices)
    return _merge_equivalents(list(by_name.values()))
