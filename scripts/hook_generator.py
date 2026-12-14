"""Generate and transparently score five original hook candidates."""
from __future__ import annotations
import re


def score_hook(text: str) -> dict:
    words=re.findall(r"\b\w+\b", text); low=text.lower()
    curiosity=min(1.0, 0.25 + 0.25*any(x in low for x in ("why", "secret", "until", "never", "what", "nobody", "mystery")) + 0.2*any(x in low for x in ("but", "then", "until", "except")) + 0.1*("?" in text))
    clarity=max(0.0, min(1.0, 1.0 - max(0,len(words)-15)*0.035 - max(0, len(words)-24)*0.03))
    emotional=min(1.0, 0.25 + 0.18*sum(x in low for x in ("lost", "betrayed", "alone", "secret", "saved", "impossible", "best friend", "terrified")))
    return {"text":text, "curiosity":round(curiosity,2), "clarity":round(clarity,2), "emotional_impact":round(emotional,2), "score":round((curiosity+clarity+emotional)/3,2)}


def generate_hooks(topic: str, archetypes: list[str] | None = None, niche: str = "Roblox Stories") -> list[dict]:
    subject=topic.strip().rstrip(".!?") or "the new character"
    setting = niche.strip() or "this story"
    templates={
      "open_loop":f"Everyone ignored {subject}—until one moment changed the {setting} story.",
      "unexpected_rule":f"The strangest rule in {setting} was simple: never open the blue door.",
      "near_miss":f"At the last second, {subject} had one chance to save their best friend.",
      "mystery_object":f"A forgotten character from {setting} left behind one item nobody could explain.",
      "social_twist":f"They blamed the quietest character, but the real story was hiding in plain sight.",
      "curiosity_question":f"Why did {subject} keep returning to the same empty place in {setting}?",
      "emotional_choice":f"{subject} could win—or keep a promise to their friend.",
      "pattern_interrupt":f"Stop scrolling: this {setting} story has a rule nobody expected."
    }
    requested=archetypes or list(templates)
    result=[]
    for archetype in requested:
        if archetype in templates and templates[archetype] not in [x["text"] for x in result]: result.append(score_hook(templates[archetype]))
    for key,text in templates.items():
        if len(result)>=5: break
        if text not in [x["text"] for x in result]: result.append(score_hook(text))
    return sorted(result[:5], key=lambda x:x["score"], reverse=True)
