"""Turns a topic into a short video script using a free cloud model."""
from __future__ import annotations

import json
import re

import requests

from . import config

NVIDIA_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
NVIDIA_MODEL = "nvidia/nemotron-3-ultra-550b-a55b"
# Tried in order if the first one fails (NVIDIA retires models without notice).
NVIDIA_MODELS = [
    "nvidia/nemotron-3-ultra-550b-a55b",
    "nvidia/nemotron-3.5-bolt-e4b",
]
OPENROUTER_MODEL = "meta-llama/llama-3.3-70b-instruct:free"

SYSTEM = """You write scripts for faceless vertical short videos (YouTube Shorts and Instagram Reels).
You always answer with one JSON object and nothing else. No markdown, no comments."""

PROMPT_TEMPLATE = """Topic: {topic}
Language: {language}
Audience: Indian viewers who like AI tools and tech tips.

Write a {seconds}-second short video script. The video is Hinglish text-on-screen
style: each beat shows one big headline on screen while the voice says the line.

Rules:
- "lines" is the spoken narration, 5 to 7 short beats, 3 to 12 words each.
- First line is a hook that stops the scroll. Last line asks to follow.
- "scenes" must have exactly the same number of items as "lines", in the same order.
- Each scene "headline" is what shows on screen for that line: 3 to 7 words,
  short and punchy. It can differ from the spoken line.
- Each scene "accent" is the one word from its headline that should be coloured.
- Each scene "label" is a tiny 2-3 word tag in lowercase, like "the setup".
- Each scene may have "bullets": 0 to 3 very short chip words (1 to 3 words each).
  Use bullets only when the line lists things. Else use an empty list.
- Do not put emojis, quotes or markdown inside any value.

Answer with exactly this JSON shape:
{{
  "title": "YouTube title under 90 characters, can end with #Shorts",
  "lines": ["...", "..."],
  "scenes": [
    {{"label": "the problem", "headline": "...", "accent": "...", "bullets": ["...", "..."]}}
  ],
  "caption": "Instagram caption, 2 short sentences, plain text",
  "hashtags": ["#tag1", "#tag2", "#tag3", "#tag4", "#tag5"]
}}"""


def _chat(url: str, api_key: str, model: str, prompt: str, extra_headers: dict | None = None) -> str:
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if extra_headers:
        headers.update(extra_headers)
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.7,
        "max_tokens": 1600,
    }
    resp = requests.post(url, json=payload, headers=headers, timeout=120)
    resp.raise_for_status()
    message = resp.json()["choices"][0]["message"]
    # Reasoning models can leave "content" empty and answer in "reasoning_content".
    return message.get("content") or message.get("reasoning_content") or ""


def _extract_json(text: str) -> dict:
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("model did not return JSON")
    return json.loads(text[start : end + 1])


def _clean_text(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().strip('"')


def _normalise(script: dict) -> dict:
    """Guarantees one scene per narration line, whatever the model returned."""
    raw_lines = script.get("lines") or []
    lines = [_clean_text(line) for line in raw_lines if _clean_text(line)]
    if not lines:
        raise ValueError("model returned no narration lines")

    raw_scenes = script.get("scenes") or []
    scenes: list[dict] = []
    for index, line in enumerate(lines):
        source = raw_scenes[index] if index < len(raw_scenes) and isinstance(raw_scenes[index], dict) else {}
        bullets = source.get("bullets") or []
        if not isinstance(bullets, list):
            bullets = []
        scenes.append(
            {
                "label": _clean_text(source.get("label")) or f"part {index + 1}",
                "headline": _clean_text(source.get("headline")) or line,
                "accent": _clean_text(source.get("accent")),
                "bullets": [_clean_text(item) for item in bullets if _clean_text(item)][:3],
            }
        )

    hashtags = script.get("hashtags") or []
    return {
        "title": _clean_text(script.get("title")) or lines[0],
        "lines": lines,
        "scenes": scenes,
        "caption": _clean_text(script.get("caption")),
        "hashtags": [str(tag).strip() for tag in hashtags if str(tag).strip()][:6],
    }


def _fallback_script(topic: str) -> dict:
    """Used when no API key is set, so the pipeline can still be tested."""
    lines = [
        f"Ye tool aapka time bachaayega: {topic}.",
        "Sabse pehle account banao, free plan se shuru karo.",
        "Phir ek chhota kaam do, output check karo.",
        "Result theek lage to roz use karo.",
        "Follow karo, roz ek naya AI tool milta hai.",
    ]
    scenes = [
        {"label": "the hook", "headline": f"{topic}", "accent": "free", "bullets": []},
        {"label": "step one", "headline": "Account banao, free plan", "accent": "free", "bullets": ["Gmail login", "Free plan", "No card"]},
        {"label": "step two", "headline": "Ek chhota kaam do", "accent": "chhota", "bullets": ["Prompt likho", "Output dekho"]},
        {"label": "step three", "headline": "Result theek? Roz use karo", "accent": "Roz", "bullets": []},
        {"label": "your turn", "headline": "Follow karo, roz naya tool", "accent": "Follow", "bullets": []},
    ]
    return _normalise(
        {
            "title": f"{topic} - free AI tool #Shorts",
            "lines": lines,
            "scenes": scenes,
            "caption": f"{topic}. Try it today. Follow for one AI tool every day.",
            "hashtags": ["#aitools", "#tech", "#shorts", "#india", "#productivity"],
        }
    )


def build_script(topic: str, seconds: int = 30) -> dict:
    prompt = PROMPT_TEMPLATE.format(topic=topic, language=config.language(), seconds=seconds)
    nvidia_key = config.get("NVIDIA_API_KEY")
    openrouter_key = config.get("OPENROUTER_API_KEY")

    if nvidia_key:
        chosen = config.get("NVIDIA_MODEL")
        models = [chosen] if chosen else NVIDIA_MODELS
        for model in models:
            try:
                text = _chat(NVIDIA_URL, nvidia_key, model, prompt)
                return _normalise(_extract_json(text))
            except Exception as exc:  # noqa: BLE001 - try the next model, then the next provider
                print(f"[llm] NVIDIA {model} failed: {exc}")

    if openrouter_key:
        try:
            text = _chat(
                OPENROUTER_URL,
                openrouter_key,
                config.get("OPENROUTER_MODEL", OPENROUTER_MODEL),
                prompt,
                {"HTTP-Referer": "https://localhost", "X-Title": "autopost"},
            )
            return _normalise(_extract_json(text))
        except Exception as exc:  # noqa: BLE001
            print(f"[llm] OpenRouter failed: {exc}")

    print("[llm] no usable API key, using the built-in template script")
    return _fallback_script(topic)


def words(text: str) -> int:
    return len(re.findall(r"\S+", text))
