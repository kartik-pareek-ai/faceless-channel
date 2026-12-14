"""Turns a topic into a short video script using a free cloud model."""
from __future__ import annotations
import json
import re
import time
import requests
from . import config
NVIDIA_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
NVIDIA_MODEL = "nvidia/nemotron-3-ultra-550b-a55b"
# Tried in order if the first one fails (NVIDIA retires models without notice).
NVIDIA_MODELS = [
    "nvidia/nemotron-3-ultra-550b-a55b",
]
OPENROUTER_MODEL = "nvidia/nemotron-3-ultra-550b-a55b:free"
GROQ_MODEL = "openai/gpt-oss-120b"
GEMINI_MODEL = "gemini-3.5-flash-lite"
def _env_models(name: str, default: list[str]) -> list[str]:
    raw = config.get(name)
    if raw:
        out = [m.strip() for m in raw.split(",") if m.strip()]
        return out or default
    return default
def _providers() -> list[tuple[str, str, str, str, dict]]:
    """(name, url, key, model, headers) - try in order. Key ho to hi list me."""
    # ORDER: Groq gpt-oss-120b pehle (Hindi benchmarks top), phir NVIDIA Nemotron,
    # OpenRouter :free backup, Gemini aakhri (sabse kamzor Hindi). Keys hon to hi include.
    out = []
    gk_first = config.get("GROQ_API_KEY")
    if gk_first:
        out.append(("Groq", GROQ_URL, gk_first, config.get("GROQ_MODEL", GROQ_MODEL), {}))
    nk = config.get("NVIDIA_API_KEY")
    if nk:
        for m in _env_models("NVIDIA_MODEL_CHAIN", NVIDIA_MODELS):
            out.append(("NVIDIA", NVIDIA_URL, nk, m, {}))
    ok = config.get("OPENROUTER_API_KEY")
    if ok:
        out.append(("OpenRouter", OPENROUTER_URL, ok,
                    config.get("OPENROUTER_MODEL", OPENROUTER_MODEL),
                    {"HTTP-Referer": "https://localhost", "X-Title": "autopost"}))
    # Groq upar pehle hi add ho gaya hai
    gem = config.get("GEMINI_API_KEY")
    if gem:
        out.append(("Gemini", GEMINI_URL, gem, config.get("GEMINI_MODEL", GEMINI_MODEL), {}))
    return out
def chat_any(prompt: str) -> str:
    """Sab providers try karo, pehla jo jawab de wahi lo. Sab fail ho to raise."""
    last = None
    for name, url, key, model, headers in _providers():
        try:
            text = _chat(url, key, model, prompt, headers)
            if not isinstance(text, str):
                text = json.dumps(text) if text is not None else ""
            if text and text.strip():
                print(f"[llm] {name} ({model}) ne jawab diya")
                return text
            print(f"[llm] {name} ({model}) khaali jawab")
        except Exception as exc:  # noqa: BLE001
            last = exc
            print(f"[llm] {name} ({model}) failed: {exc}")
    raise RuntimeError(f"koi LLM provider kaam nahi kiya (last: {last})")
def chat_json(prompt: str) -> dict:
    """Ask the providers in order for one JSON object and parse it.

    Same provider order as ``chat_any``. Raises when no key works, so the
    caller can fall back to its own safe template.
    """
    providers = _providers()
    if not providers:
        raise RuntimeError("koi LLM API key set nahi hai (.env check karo)")
    last = None
    for name, url, key, model, headers in providers:
        try:
            text = _chat(url, key, model, prompt, headers)
            if not isinstance(text, str):
                return text if isinstance(text, dict) else {}
            return _extract_json(text)
        except Exception as exc:  # noqa: BLE001 - try the next provider
            last = exc
            print(f"[llm] {name} ({model}) failed: {exc}")
    raise RuntimeError(f"no LLM key worked (last: {last})")


SYSTEM = """You write scripts for faceless vertical short videos (YouTube Shorts and Instagram Reels).
LANGUAGE RULE (highest priority): write every value in English only. No Hindi, no Hinglish, no other language; Indian names stay proper nouns inside English sentences.
You always answer with one JSON object and nothing else. No markdown, no comments."""
PROMPT_TEMPLATE = """Topic: {topic}
Language: english only (mandatory; see system rule)
Audience: Indian viewers who like AI tools and tech tips.
Write a {seconds}-second short video script in English. The video is text-on-screen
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
        "max_tokens": 4000,
    }
    last_exc = None
    for attempt in range(3):
        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=120)
            if resp.status_code in (429, 500, 502, 503) and attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(2)
                continue
            raise
        resp.raise_for_status()
        message = resp.json()["choices"][0]["message"]
        # Reasoning models can leave "content" empty and answer in "reasoning_content".
        text = (message.get("content") or message.get("reasoning_content") or "").strip()
        if text or attempt == 2:
            return text
        time.sleep(2)
    if last_exc:
        raise last_exc
    return ""
def _extract_json(text: str) -> dict:
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("model did not return JSON")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        pass
    # Fallback: trailing junk/multiple JSON - pehla balanced {...} nikaalo
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(text[start : i + 1])
    raise ValueError("model did not return valid JSON")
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
    prompt = PROMPT_TEMPLATE.format(topic=topic, language="english", seconds=seconds)
    try:
        text = chat_any(prompt)
        return _normalise(_extract_json(text))
    except Exception as exc:  # noqa: BLE001
        print(f"[llm] sab providers fail ({exc}); template script use hoga")
        return _fallback_script(topic)
def words(text: str) -> int:
    return len(re.findall(r"\S+", text))
