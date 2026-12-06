"""The one place a language model is called.

A model is used only to read messy notes (see intake.py), to read the label in a photo (see
photos.py) and to word a plan (see words.py). It never chooses a source, a schedule or a time in
the plan. With no key, or on any failure, reader() or the call returns None and the
caller falls back to plain rules and says so.

Set-up (spec 121): put LLM_PROVIDER (groq, openai or openrouter), LLM_API_KEY and, if wanted,
LLM_MODEL in a .env file in the repo root (it is git-ignored), or in the host's environment settings.
LLM_VISION_MODEL names the model that reads photos (spec 140); without it no photo is ever sent.
"""
import base64
import json
import os
import re
import socket
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIMEOUT_SECONDS = 5
PHOTO_TIMEOUT_SECONDS = 15  # a picture takes longer to read than a line of text
# Some providers refuse Python's default user agent (Groq answers 403, "error code 1010"). A generic name, saying nothing about who runs it.
USER_AGENT = "notes-reader/1.0"
WAIT_IF_NOT_SAID = 10   # seconds to wait for a busy provider that does not say how long
LONGEST_WAIT = 60

# Each provider's address is fixed here on purpose: no address is ever read from the environment.
PROVIDERS = {
    "groq": {"label": "Groq", "url": "https://api.groq.com/openai/v1/chat/completions", "model": "openai/gpt-oss-120b"},  # 36 of 40 outside notes
    "openai": {"label": "OpenAI", "url": "https://api.openai.com/v1/chat/completions", "model": "gpt-4o-mini"},
    "openrouter": {"label": "OpenRouter", "url": "https://openrouter.ai/api/v1/chat/completions", "model": None},
}


def _load_env():
    """Read KEY=VALUE lines from .env, without overriding what is already set."""
    path = os.path.join(ROOT, ".env")
    if not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


_load_env()


def _settings(provider, model):
    """What each provider is asked for on top of the strict answer shape."""
    if provider == "groq" and model.startswith("openai/gpt-oss"):
        return {"reasoning_effort": "low", "include_reasoning": False}  # stay inside the time limit; keep the answer pure JSON
    if provider == "groq" and model.startswith("qwen/"):
        return {"reasoning_format": "hidden"}  # with its thinking in the reply, Qwen's JSON came back broken (HTTP 400)
    if provider == "openrouter":
        return {"provider": {"data_collection": "deny"}}  # only providers that do not collect data
    return {}


def _seconds(value):
    try:
        return max(0, int(float(value)))
    except (TypeError, ValueError):
        return WAIT_IF_NOT_SAID


class _Provider:
    """Asks one model for one JSON answer. Any problem at all gives None, and `problem` says what it was."""

    def __init__(self, provider, key, model):
        self.provider, self.label, self.name = provider, PROVIDERS[provider]["label"], model
        self._key, self._url = key, PROVIDERS[provider]["url"]
        self.problem = self.retry_after = self.usage = None

    def __call__(self, system, user, schema, image=None):
        """`image` is a JPEG's bytes to send with the question, for a model that reads pictures (spec 140)."""
        self.problem = self.retry_after = self.usage = None
        wait = TIMEOUT_SECONDS if image is None else PHOTO_TIMEOUT_SECONDS
        if image is not None:
            user = [{"type": "text", "text": user},
                    {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(image).decode()}}]
        body = {"model": self.name,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "response_format": {"type": "json_schema", "json_schema": {"name": "reading", "strict": True, "schema": schema}},
                **_settings(self.provider, self.name)}
        request = urllib.request.Request(self._url, data=json.dumps(body).encode(), method="POST",
                                         headers={"Authorization": f"Bearer {self._key}", "Content-Type": "application/json", "User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=wait) as response:
                reply = json.load(response)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                self.problem = f"{self.label} is busy (too many requests right now)"
                self.retry_after = _seconds(e.headers.get("Retry-After") if e.headers else None)
            else:
                self.problem = f"{self.label} refused the request (HTTP {e.code})"
            return None
        except urllib.error.URLError as e:
            slow = isinstance(e.reason, (TimeoutError, socket.timeout))
            self.problem = f"{self.label} took longer than {wait} seconds" if slow else f"could not reach {self.label}"
            self.retry_after = WAIT_IF_NOT_SAID  # worth one more try in a scoring run; a person waiting gets the rules at once
            return None
        except (TimeoutError, socket.timeout):
            self.problem = f"{self.label} took longer than {wait} seconds"
            self.retry_after = WAIT_IF_NOT_SAID
            return None
        except Exception:
            self.problem = f"{self.label}'s reply was not the answer asked for"
            return None
        try:
            self.usage = reply.get("usage")
            return json.loads(reply["choices"][0]["message"]["content"])
        except Exception:  # refusal, empty content, not JSON
            self.problem = f"{self.label}'s reply was not the answer asked for"
            return None


def _setup():
    """(provider, key, model, problem) from LLM_PROVIDER, LLM_API_KEY and LLM_MODEL. Keys named for other tools are never read."""
    provider = os.environ.get("LLM_PROVIDER", "").strip().lower()
    key = os.environ.get("LLM_API_KEY", "").strip()
    model = os.environ.get("LLM_MODEL", "").strip()
    if not provider and not key:
        return None, None, None, None  # nothing set up: the rules read, by choice
    if not provider:
        return None, None, None, "LLM_API_KEY is set but LLM_PROVIDER is not (groq, openai or openrouter)"
    if provider not in PROVIDERS:
        return None, None, None, f"LLM_PROVIDER is '{provider}', which is not groq, openai or openrouter"
    if not key:
        return None, None, None, f"LLM_PROVIDER is {provider} but LLM_API_KEY is empty"
    model = model or PROVIDERS[provider]["model"]
    if not model:
        return None, None, None, f"LLM_MODEL is needed for {provider}"
    return provider, key, model, None


def reader():
    """A callable ask(system, user, schema) -> dict or None, or None when no model is set up."""
    provider, key, model, _problem = _setup()
    return _Provider(provider, key, model) if provider else None


def viewer():
    """A callable ask(system, user, schema, image=jpeg bytes) -> dict or None for reading a photo, or None when no
    vision model is set up: LLM_VISION_MODEL beside the provider and key (spec 140 rule 11)."""
    provider, key, _model, _problem = _setup()
    model = os.environ.get("LLM_VISION_MODEL", "").strip()
    return _Provider(provider, key, model) if provider and model else None


def setup_problem():
    """Why a model that someone tried to set up cannot be used, or None (also None when nothing is set up)."""
    return _setup()[3]


def ask_patiently(ask, system, user, schema, tries=6, sleep=time.sleep):
    """For scoring runs only, never while a person waits: when the provider is busy, slow or unreachable, wait as
    long as it asks (10 seconds if it does not say, at most a minute) and ask again, up to `tries` times in all.
    Returns (answer or None, waits)."""
    waits = 0
    for attempt in range(tries):
        answer = ask(system, user, schema)
        busy = answer is None and getattr(ask, "retry_after", None) is not None
        if not busy or attempt == tries - 1:
            return answer, waits
        sleep(min(max(ask.retry_after, 1), LONGEST_WAIT))
        waits += 1
    return None, waits


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_VIN = re.compile(r"\b(?=[A-HJ-NPR-Z0-9]*[A-HJ-NPR-Z])(?=[A-HJ-NPR-Z0-9]*\d)[A-HJ-NPR-Z0-9]{17}\b")
_PHONE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b|\b[6-9]\d{9}\b")


def redact(text):
    """Remove email addresses, vehicle identification numbers and phone numbers before a note leaves the machine."""
    text = _EMAIL.sub("[email]", text)
    text = _VIN.sub("[vin]", text)
    return _PHONE.sub("[phone]", text)
