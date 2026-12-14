"""Generate optimized YouTube metadata drafts (free, offline heuristics).

All generation is local and deterministic so the studio never depends on a
paid API. An optional LLM hook exists for richer copy but is disabled by
default (see :func:`get_metadata_generator`).
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Optional, Sequence

from ..errors import MetadataError
from ..logging_setup import get_logger
from .models import MetadataDraft

logger = get_logger(__name__)

_STOPWORDS = set(
    """
a about above after again against all am an and any are aren't as at be because been
before being below between both but by can can't cannot could couldn't did didn't do
does doesn't doing don't down during each few for from further had hadn't has hasn't
have haven't having he he'd he'll he's her here here's hers herself him himself his how
how's i i'd i'll i'm i've if in into is isn't it it's its itself let's me more most
mustn't my myself no nor not of off on once only or other ought our ours ourselves out
over own same shan't she she'd she'll she's should shouldn't so some such than that
that's the their theirs them themselves then there there's these they they'd they'll
they're they've this those through to too under until up very was wasn't we we'd we'll
we're we've were weren't what what's when when's where where's which while who who's
whom why why's with won't would wouldn't you you'd you'll you're you've your yours
yourself yourselves this that these those get got just like really really want need
make makes things thing going go going lot lots many much also still even way ways
one two three first second thing stuff people world time day today year years
""".split()
)


def extract_keywords(text: str, n: int = 12) -> list[str]:
    """Return the top-*n* content keywords (lowercased, de-pluralized-ish)."""
    words = re.findall(r"[a-zA-Z][a-zA-Z']{2,}", text.lower())
    words = [w for w in words if w not in _STOPWORDS and len(w) > 2]
    # simple plural collapse
    counts = Counter(words)
    seen: set[str] = set()
    result: list[str] = []
    for w, _ in counts.most_common(n * 3):
        base = w[:-1] if w.endswith("s") and counts.get(w[:-1], 0) == 0 else w
        if base in seen:
            continue
        seen.add(base)
        result.append(w)
        if len(result) >= n:
            break
    return result


_TITLE_TEMPLATES = [
    "{}: The Only Guide You Need in 2026",
    "How to {} (Beginner to Pro)",
    "I Tried {} — Here's What Happened",
    "Stop Doing This If You Want to {}",
    "{} Explained in 60 Seconds",
    "The Truth About {} Nobody Tells You",
    "5 {} Mistakes You're Probably Making",
    "Why {} Is Easier Than You Think",
]


def _title_capitalize(phrase: str) -> str:
    return " ".join(w.capitalize() if len(w) > 2 else w for w in phrase.split())


def generate_titles(keywords: Sequence[str], num: int = 3) -> list[str]:
    kw = " ".join(keywords[:3]) if keywords else "this topic"
    kw_clean = _title_capitalize(kw)
    titles: list[str] = []
    for tmpl in _TITLE_TEMPLATES:
        t = tmpl.format(kw_clean)
        if t not in titles:
            titles.append(t)
        if len(titles) >= num:
            break
    # Guarantee the requested count.
    while len(titles) < num:
        titles.append(f"{kw_clean} — Tips, Tricks & Secrets")
    return titles[:num]


def generate_hashtags(keywords: Sequence[str], num: int = 8) -> list[str]:
    tags = []
    for k in keywords:
        tags.append(f"#{k.replace(' ', '')}")
        if len(tags) >= num:
            break
    # Always include the universal shorts tag.
    if "#shorts" not in tags:
        tags.append("#shorts")
    return tags[:num]


def generate_tags(keywords: Sequence[str], title_kw: str = "") -> list[str]:
    tags = list(keywords)
    if title_kw:
        tags.append(title_kw)
    # Long-tail combos.
    if len(keywords) >= 2:
        tags.append(f"{keywords[0]} {keywords[1]}")
    tags.append("shorts")
    tags.append("youtube shorts")
    # de-dup, keep order
    seen = set()
    out = []
    for t in tags:
        if t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out[:25]


def generate_description(
    title: str, keywords: Sequence[str], transcript_text: str = ""
) -> str:
    kw_line = ", ".join(keywords[:6]) if keywords else "your topic"
    # Pull a short summary sentence from the transcript if available.
    summary = ""
    if transcript_text:
        sentence = re.split(r"(?<=[.!?])\s+", transcript_text.strip())
        summary = sentence[0][:180] if sentence else ""
    lines = [
        f"{title}",
        "",
        "🔥 In this Short we break down the essentials so you can take action today.",
        "",
        summary,
        "",
        "⏱️ WHAT YOU'LL LEARN",
        f"• The core idea behind {kw_line.split(',')[0] if kw_line else 'this topic'}",
        "• A simple step-by-step you can apply right now",
        "• Common mistakes to avoid",
        "",
        "📌 Chapters / timestamps: (add your own)",
        "00:00 Intro",
        "00:05 Main tip",
        "00:45 Outro",
        "",
        "💬 Drop a comment with your biggest question — I reply to as many as I can.",
        "",
        "🔔 Subscribe for a new Short every day.",
        "",
        f"#{' #'.join([t.lstrip('#') for t in generate_hashtags(keywords, 6)])}",
        "",
        "—",
        "This description was drafted by YouTube Studio Core. Review before publishing.",
    ]
    return "\n".join(lines).strip()


def generate_pinned_comment(keywords: Sequence[str]) -> str:
    kw = keywords[0] if keywords else "this"
    return (
        f"Which part surprised you most — the {kw} tip or the mistake section? "
        "Let me know below 👇\n"
        "📩 Want the full walkthrough? Subscribe and turn on notifications 🔔"
    )


def generate_thumbnail_concepts(keywords: Sequence[str], title: str = "") -> list[str]:
    kw = keywords[0] if keywords else "the result"
    return [
        f"Big bold text: \"{_title_capitalize(kw)}\" over a shocked-face expression",
        f"Before/after split: messy vs. clean {kw}, with a red circle on the fix",
        f"Close-up of {kw} with arrow + \"How To\" sticker and yellow accent border",
        "You (or a placeholder) pointing at the screen with a curious headline",
    ]


def generate_narration_script(
    transcript_text: str, sentences: int = 4
) -> str:
    """Produce a short voiceover narration script from source text."""
    if not transcript_text:
        return "Write a 30-60 second hook-driven narration here."
    parts = re.split(r"(?<=[.!?])\s+", transcript_text.strip())
    parts = [p for p in parts if len(p) > 10]
    picked = parts[:sentences]
    hook = "Hey — quick story before the tip."
    body = " ".join(picked)
    cta = "If that helped, smash subscribe and I'll see you in the next one."
    return f"{hook}\n\n{body}\n\n{cta}"


def generate_metadata(
    text: str,
    *,
    num_titles: int = 3,
    num_hashtags: int = 8,
    engine: str = "heuristic",
) -> MetadataDraft:
    """Generate a full metadata draft from source *text* (transcript/notes)."""
    if not text or not text.strip():
        raise MetadataError("Cannot generate metadata from empty text.")
    keywords = extract_keywords(text, n=12)
    titles = generate_titles(keywords, num_titles)
    hashtags = generate_hashtags(keywords, num_hashtags)
    tags = generate_tags(keywords, titles[0])
    description = generate_description(titles[0], keywords, text)
    pinned = generate_pinned_comment(keywords)
    thumbs = generate_thumbnail_concepts(keywords, titles[0])
    return MetadataDraft(
        titles=titles,
        description=description,
        tags=tags,
        hashtags=hashtags,
        pinned_comment=pinned,
        thumbnail_concepts=thumbs,
        keywords=keywords,
        engine=engine,
    )
