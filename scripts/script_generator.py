"""Original short-story drafts; optional Gemini/Groq with a local fallback."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from scripts.common import load_profile
from scripts.fact_ledger import build_fact_ledger
from scripts.hook_generator import generate_hooks
from scripts.pacing_engine import build_pacing_map, estimate_duration


def _local_story(topic: str, hook: str, profile: dict) -> str:
    """Generate an original draft without sending user text to a service."""
    niche = profile["niche"]
    if "roblox" not in niche.lower():
        return (
            hook + " A small choice set the story in motion. "
            f"At first, {topic} seemed impossible to solve. "
            "Then one overlooked detail changed what everyone believed. "
                "The main character took a risk, helped someone else, and found a way forward. "
                "Then a small detail revealed a second challenge. They paused, chose the honest "
                "option, and discovered that others had been waiting for someone to act first. "
                "That decision changed the ending and revealed that the answer had been there "
                "from the beginning."
            )

    # Six different narrative frames reduce repeated scene ordering. The topic
    # hash makes a given topic stable across runs without Python hash randomization.
    frame = hashlib.sha256(topic.casefold().encode("utf-8")).digest()[0] % 6
    frames = [
        ["Mia joined a server where everyone wore the same gray outfit.",
         f"A player called {topic} offered her a wooden key for her rarest pet.",
         "She almost accepted, until the key matched a locked room under the map.",
         "Inside, the missing pets were waiting—and the trade was a trap.",
         "Mia freed them, but one pet followed her home with her username on its tag."],
        ["On his first day, Jay found a lobby with an impossible winning streak.",
         "The same player won every round, even while their account looked offline.",
         "Jay reviewed a replay and spotted a hidden door opening for one second.",
         "Behind it was a clue: the winner had to help someone else escape.",
         "Jay gave up the trophy. The lobby changed, and the silent player finally spoke."],
        [f"A friend warned Sam never to accept a midnight invite about {topic}.",
         "At 11:58, an invite appeared from an account deleted months earlier.",
         "Sam joined an empty map and heard footsteps getting closer.",
         "A sign said, 'Bring one friend, or stay forever.' Sam invited the friend who warned them.",
         "The map vanished. Their friend admitted it was a badly planned test and apologized."],
        ["Nia found a free badge hidden behind the spawn point.",
         f"The badge description contained one clue: {topic} was not the real prize.",
         "Every player who touched it lost their inventory for a round.",
         "Nia noticed the timer stopped whenever someone helped a newcomer.",
         "The team solved the puzzle together, and the badge unlocked a shared room instead."],
        ["A new player kept standing beside the same empty seat in the cafe map.",
         f"When Leo asked why, the player typed a name connected to {topic}.",
         "The name matched a hidden memorial built by the game's community.",
         "Leo invited the server to add one kind message instead of making jokes.",
         "By the next day, the empty seat had become the most visited place in the map."],
        [f"The server announced a challenge: solve {topic} before the lights went out.",
         "Rae sprinted for the obvious clue, but every door led back to spawn.",
         "A quiet teammate pointed out that the map's shadows moved the wrong way.",
         "They followed the shadows and found the real clue behind the scoreboard.",
         "Rae shared the win with the teammate—and learned not to ignore quiet players."],
    ]
    endings = [
        "After that, the server changed its rules so nobody could trick a friend with a fake trade again.",
        "From that round on, the team checked the replay together before deciding who deserved the win.",
        "Sam kept the lesson: a scary moment is not proof, and a real friend listens to the explanation.",
        "The badge became a reminder that the best rewards were the ones the whole server could share.",
        "The community kept the seat open, turning one awkward silence into a place where newcomers felt welcome.",
        "Rae saved the replay so the next new player would know that asking for help was part of the game.",
    ]
    return hook + " " + " ".join(frames[frame]) + " " + endings[frame]


def _llm_script(topic: str, hook: str, profile: dict) -> str | None:
    """Use configured hosted provider; return None on errors for local fallback."""
    key = os.getenv("GEMINI_API_KEY")
    if key:
        try:
            import requests
            model = os.getenv("YTSC_GEMINI_MODEL", "gemini-2.0-flash")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            response = requests.post(
                url, params={"key": key},
                json={"contents": [{"parts": [{"text": (
                    f"Write a fully original fictional {profile['niche']} short, "
                    f"30–60 seconds at {profile['target_wpm']} WPM. Start with this "
                    f"hook: {hook}. Topic: {topic}. Use setup, escalation, twist, "
                    "resolution and natural narration. No factual claims about real people. "
                    "Return narration only."
                )}]}], "generationConfig": {"temperature": 0.9}}, timeout=40)
            response.raise_for_status()
            return response.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception:
            return None

    key = os.getenv("GROQ_API_KEY")
    if key:
        try:
            import requests
            response = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": os.getenv("YTSC_GROQ_MODEL", "llama-3.1-8b-instant"),
                      "messages": [{"role": "user", "content": (
                          f"Write an original fictional 30–60 second {profile['niche']} "
                          f"story. Hook: {hook}. Topic: {topic}. Use setup, escalation, "
                          "twist, resolution. Narration only."
                      )}], "temperature": 0.9}, timeout=40)
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"].strip()
        except Exception:
            return None
    return None


def generate_story(topic: str, profile: dict | None = None, hook: str | None = None,
                   use_llm: bool = True) -> dict:
    profile = profile or load_profile()
    if not isinstance(topic, str) or not topic.strip():
        raise ValueError("A non-empty story topic is required")
    hooks = generate_hooks(topic, profile.get("hook_archetypes"), niche=profile["niche"])
    selected = hook or hooks[0]["text"]
    provider_script = _llm_script(topic, selected, profile) if use_llm else None
    script = provider_script or _local_story(topic, selected, profile)
    pacing = build_pacing_map(script, profile)
    duration = estimate_duration(script, profile)
    return {
        "topic": topic, "niche": profile["niche"], "language": profile["language"],
        "hook_options": hooks, "selected_hook": selected, "script": script,
        "estimated_duration_seconds": duration,
        "duration_target_ok": 30 <= duration <= 60, "fictional": True,
        "disclosure": f"Fictional {profile['niche']} story; review applicable synthetic-media and platform disclosure requirements before publishing.",
        "shot_list": pacing, "pacing_map": pacing,
        "fact_ledger": build_fact_ledger(script, fictional=True),
        "pronunciation_guide": [],
        "generator": "hosted_provider" if provider_script else "local_fallback",
    }


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("topic")
    parser.add_argument("--output", default="artifacts/story.json")
    parser.add_argument("--profile")
    parser.add_argument("--local", action="store_true")
    args = parser.parse_args(argv)
    result = generate_story(args.topic, load_profile(args.profile), use_llm=not args.local)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(output), "duration": result["estimated_duration_seconds"],
                      "generator": result["generator"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
