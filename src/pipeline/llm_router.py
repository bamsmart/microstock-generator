"""
100% Free-Tier Cloud LLM & Vision Router with Automatic Fallback.
Zero paid APIs, zero credit card, zero Ollama dependency.

Text Chain (Step 1 Research & Prompt Engineering):
  1. Groq Free Tier (openai/gpt-oss-120b -> openai/gpt-oss-20b -> qwen/qwen3.8-27b)
  2. Google AI Studio Gemini Free Tier (gemini-3.8-flash -> gemini-3.5-flash-lite -> gemini-2.5-flash-lite)
  3. NVIDIA NIM Free Tier (qwen/qwen3.8-27b -> nvidia/nemotron-3.5-super-vl-120b-a12b)
  4. GitHub Models Free Tier (openai/gpt-4o-mini)
  5. OpenRouter Free Auto-Router (openrouter/free)

Vision Chain (Step 2 QC + Adobe Stock SEO Metadata in 1 single API call):
  1. Google AI Studio Gemini Free Tier (gemini-3.8-flash -> gemini-3.5-flash-lite -> gemini-2.5-flash-lite)
  2. Groq Free Tier Vision (qwen/qwen3.8-27b native multimodal, 30 RPM / 1,000 RPD)
  3. NVIDIA NIM Free Tier Vision (nvidia/nemotron-3.5-super-vl-120b-a12b -> gemma-4-31b-it -> llama-3.2-90b-vision-instruct)
  4. GitHub Models Free Tier Vision (openai/gpt-4o-mini -> openai/gpt-4o)
  5. OpenRouter Free Auto-Router (openrouter/free -> nemotron-3.5-super-vl:free -> gemma-4-31b-it:free)

Note: Mistral AI free tier is retired (now requires paid billing / returns HTTP 402).
"""

import base64
import json
import os
import random
import re
import ssl
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from .logger import redact_secrets

DEFAULT_GEMINI_FALLBACK_MODELS = ["gemini-3.5-flash"]


def build_ssl_context() -> ssl.SSLContext:
    """Create an SSLContext using certifi CA bundle (fixes macOS python.org SSL_VERIFY_FAILED)."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _extract_json_block(text: str) -> str:
    """Extract clean JSON from markdown code fences or raw LLM text."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned, flags=re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    start_obj = cleaned.find("{")
    start_arr = cleaned.find("[")
    starts = [i for i in (start_obj, start_arr) if i != -1]
    if not starts:
        return cleaned
    start = min(starts)
    open_ch = cleaned[start]
    close_ch = "}" if open_ch == "{" else "]"
    end = cleaned.rfind(close_ch)
    if end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


def _dedupe_models(*models: Any) -> List[str]:
    """Build an ordered unique list of non-empty model names."""
    seen: set = set()
    out: List[str] = []
    for item in models:
        if isinstance(item, (list, tuple)):
            for sub in item:
                m = str(sub).strip()
                if m and m not in seen:
                    seen.add(m)
                    out.append(m)
        elif item:
            m = str(item).strip()
            if m and m not in seen:
                seen.add(m)
                out.append(m)
    return out


class FreeTierLLMRouter:
    """Routes text and vision requests across free-tier providers with rate-limit throttling."""

    def __init__(
        self,
        gemini_model: str = "gemini-3.5-flash-lite",
        gemini_fallback_models: Optional[List[str]] = None,
        groq_model: str = "openai/gpt-oss-120b",
        groq_vision_model: str = "qwen/qwen3.8-27b",
        nvidia_text_model: str = "qwen/qwen3.8-27b",
        nvidia_vision_model: str = "nvidia/nemotron-3.5-super-vl-120b-a12b",
        github_text_model: str = "openai/gpt-4o-mini",
        github_vision_model: str = "openai/gpt-4o-mini",
        mistral_model: str = "mistral-small-latest",
        openrouter_text_model: str = "openrouter/free",
        openrouter_vision_model: str = "openrouter/free",
        min_delay_sec: float = 4.5,
        timeout_sec: int = 25,
    ):
        self.gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.groq_key = os.getenv("GROQ_API_KEY", "").strip()
        self.nvidia_key = os.getenv("NVIDIA_API_KEY", "").strip()
        self.github_key = os.getenv("GITHUB_TOKEN", "").strip()
        self.openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
        # Mistral free tier retired (HTTP 402 billing required); kept ignored for backward compatibility.
        self.mistral_key = ""

        self.gemini_model = gemini_model
        self.gemini_fallback_models = list(
            gemini_fallback_models if gemini_fallback_models is not None else DEFAULT_GEMINI_FALLBACK_MODELS
        )
        self.groq_model = groq_model
        self.groq_vision_model = groq_vision_model
        self.nvidia_text_model = nvidia_text_model
        self.nvidia_vision_model = nvidia_vision_model
        self.github_text_model = github_text_model
        self.github_vision_model = github_vision_model
        self.mistral_model = mistral_model
        self.openrouter_text_model = openrouter_text_model
        self.openrouter_vision_model = openrouter_vision_model

        self.min_delay_sec = max(0.0, float(min_delay_sec))
        self.timeout_sec = timeout_sec
        self._last_call_ts: float = 0.0
        self._ssl_ctx = build_ssl_context()
        # Circuit breaker: permanent disables vs transient/503 half-open cooldown
        self._disabled_providers: Dict[str, str] = {}
        self._cooldown_until: Dict[str, float] = {}
        self._consecutive_failures: Dict[str, int] = {}
        self.transient_cooldown_sec: float = 60.0
        self.spike_cooldown_sec: float = 180.0

    def _is_permanent_or_quota_error(self, err_msg: str) -> bool:
        low = err_msg.lower()
        triggers = (
            "404", "not_found", "model_decommissioned", "model_not_found",
            "401", "403", "api_key_invalid", "invalid api key", "unauthorized",
            "402", "payment required", "billing_no_api_budget", "billing",
            "subscription", "insufficient_quota", "credits",
            "resource_exhausted", "daily limit", "quota",
        )
        return any(t in low for t in triggers)

    def _is_provider_available(self, provider: str) -> bool:
        if provider == "mistral":
            return False
        if provider in self._disabled_providers:
            return False
        until = self._cooldown_until.get(provider)
        if until is not None:
            if time.monotonic() < until:
                return False
            self._cooldown_until.pop(provider, None)
            self._consecutive_failures[provider] = 0
        return True

    def _record_success(self, provider: str):
        self._consecutive_failures[provider] = 0
        self._cooldown_until.pop(provider, None)

    def _record_failure(self, provider: str, err_msg: str, log_callback=None):
        low = err_msg.lower()
        is_transient_503 = "503" in low or "unavailable" in low or "high demand" in low
        count = self._consecutive_failures.get(provider, 0) + 1
        self._consecutive_failures[provider] = count
        if self._is_permanent_or_quota_error(err_msg):
            self._disabled_providers[provider] = "quota/billing/auth/model error"
            if log_callback:
                log_callback(f"     ⚡ Circuit breaker: disabling '{provider}' for rest of run (quota/billing/auth error).")
            return
        threshold = 3 if is_transient_503 else 2
        if count >= threshold:
            cooldown = self.spike_cooldown_sec if is_transient_503 else self.transient_cooldown_sec
            self._cooldown_until[provider] = time.monotonic() + cooldown
            if log_callback:
                reason = "503 spike" if is_transient_503 else "transient"
                log_callback(
                    f"     ⚡ Circuit breaker: cooling down '{provider}' for {int(cooldown)}s "
                    f"({count} consecutive {reason} errors)."
                )

    def available_text_providers(self) -> List[str]:
        providers: List[str] = []
        if self.gemini_key and self._is_provider_available("gemini"):
            providers.append("gemini")
        if self.groq_key and self._is_provider_available("groq"):
            providers.append("groq")
        if self.nvidia_key and self._is_provider_available("nvidia"):
            providers.append("nvidia")
        if self.github_key and self._is_provider_available("github"):
            providers.append("github")
        if self.openrouter_key and self._is_provider_available("openrouter"):
            providers.append("openrouter")
        return providers

    def available_vision_providers(self) -> List[str]:
        providers: List[str] = []
        if self.gemini_key and self._is_provider_available("gemini"):
            providers.append("gemini")
        if self.groq_key and self._is_provider_available("groq"):
            providers.append("groq")
        if self.nvidia_key and self._is_provider_available("nvidia"):
            providers.append("nvidia")
        if self.github_key and self._is_provider_available("github"):
            providers.append("github")
        if self.openrouter_key and self._is_provider_available("openrouter"):
            providers.append("openrouter")
        return providers

    def _throttle(self, log_callback=None):
        """Enforce gentle RPM spacing so free-tier quotas stay healthy."""
        if self.min_delay_sec <= 0:
            return
        now = time.monotonic()
        elapsed = now - self._last_call_ts
        if self._last_call_ts > 0 and elapsed < self.min_delay_sec:
            wait = (self.min_delay_sec - elapsed) + random.uniform(0.0, 1.0)
            if log_callback and wait >= 0.5:
                log_callback(f"     ⏳ Rate-limit spacing ({wait:.1f}s)...")
            time.sleep(wait)
        self._last_call_ts = time.monotonic()

    def _http_post_json(
        self,
        url: str,
        payload: Dict[str, Any],
        headers: Dict[str, str],
    ) -> Dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec, context=self._ssl_ctx) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw)
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="ignore")[:300]
            except Exception:
                pass
            detail = f"{e} | {err_body}" if err_body else str(e)
            raise RuntimeError(redact_secrets(detail)) from None

    def _call_openai_compat(
        self,
        endpoint: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_content: Any,
        expect_json: bool = True,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> str:
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "MicrostockGenerator/3.2",
        }
        if extra_headers:
            headers.update(extra_headers)

        payload: Dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            "temperature": 0.4,
        }
        if expect_json:
            payload["response_format"] = {"type": "json_object"}

        data = self._http_post_json(endpoint, payload, headers)
        content = (data.get("choices") or [{}])[0].get("message", {}).get("content")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Empty or null content in OpenAI-compatible response")
        return content

    def _call_openai_compat_candidates(
        self,
        endpoint: str,
        api_key: str,
        models: List[str],
        system_prompt: str,
        user_content: Any,
        expect_json: bool = True,
        allow_no_json_fallback: bool = True,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> str:
        """Try an ordered list of OpenAI-compatible models until one succeeds or a fatal error occurs."""
        raw: Optional[str] = None
        last_err: Optional[Exception] = None
        for model in models:
            try:
                raw = self._call_openai_compat(
                    endpoint=endpoint,
                    api_key=api_key,
                    model=model,
                    system_prompt=system_prompt,
                    user_content=user_content,
                    expect_json=expect_json,
                    extra_headers=extra_headers,
                )
                return raw
            except Exception as err:
                last_err = err
                low = str(err).lower()
                if expect_json and allow_no_json_fallback and (
                    "response_format" in low or "json_object" in low or "400" in low
                ):
                    try:
                        return self._call_openai_compat(
                            endpoint=endpoint,
                            api_key=api_key,
                            model=model,
                            system_prompt=system_prompt,
                            user_content=user_content,
                            expect_json=False,
                            extra_headers=extra_headers,
                        )
                    except Exception as inner_err:
                        last_err = inner_err
                        low = str(inner_err).lower()
                if any(
                    tok in low
                    for tok in (
                        "404", "not_found", "model_decommissioned", "model_not_found",
                        "unavailable for free", "does not support", "bad request", "400",
                    )
                ):
                    continue
                raise
        raise last_err or RuntimeError("All candidate models failed")

    def _call_gemini(
        self,
        system_prompt: str,
        user_text: str,
        image_bytes: Optional[bytes] = None,
        mime_type: str = "image/jpeg",
        expect_json: bool = True,
        model_override: Optional[str] = None,
    ) -> str:
        """Calls Gemini Free Tier via google-genai SDK (or REST fallback)."""
        model_name = model_override or self.gemini_model
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(
                api_key=self.gemini_key,
                http_options=types.HttpOptions(timeout=int(self.timeout_sec * 1000)),
            )
            contents: List[Any] = [user_text]
            if image_bytes is not None:
                contents.append(types.Part.from_bytes(data=image_bytes, mime_type=mime_type))

            cfg_kwargs: Dict[str, Any] = {
                "system_instruction": system_prompt,
                "temperature": 0.4,
            }
            if expect_json:
                cfg_kwargs["response_mime_type"] = "application/json"

            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(**cfg_kwargs),
            )
            return (response.text or "").strip()
        except ImportError:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model_name}:generateContent"
            )
            parts: List[Dict[str, Any]] = [{"text": user_text}]
            if image_bytes is not None:
                parts.append({
                    "inline_data": {
                        "mime_type": mime_type,
                        "data": base64.b64encode(image_bytes).decode("ascii"),
                    }
                })
            payload: Dict[str, Any] = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"parts": parts}],
                "generationConfig": {"temperature": 0.4},
            }
            if expect_json:
                payload["generationConfig"]["responseMimeType"] = "application/json"

            data = self._http_post_json(
                url,
                payload,
                {
                    "Content-Type": "application/json",
                    "x-goog-api-key": self.gemini_key,
                },
            )
            return data["candidates"][0]["content"]["parts"][0]["text"]

    def _call_gemini_with_fallbacks(
        self,
        system_prompt: str,
        user_text: str,
        image_bytes: Optional[bytes] = None,
        mime_type: str = "image/jpeg",
        expect_json: bool = True,
        log_callback=None,
        primary_model: Optional[str] = None,
    ) -> str:
        """Call primary Gemini model, retrying once on 503 and falling back to Flash-Lite models."""
        candidates = _dedupe_models(primary_model, self.gemini_model, self.gemini_fallback_models)
        last_err: Optional[Exception] = None
        for idx, model_name in enumerate(candidates):
            try:
                return self._call_gemini(
                    system_prompt=system_prompt,
                    user_text=user_text,
                    image_bytes=image_bytes,
                    mime_type=mime_type,
                    expect_json=expect_json,
                    model_override=model_name,
                )
            except Exception as ge:
                last_err = ge
                low = str(ge).lower()
                if any(auth in low for auth in ("401", "403", "api_key_invalid", "invalid api key", "unauthorized")):
                    raise
                is_spike = any(tok in low for tok in ("503", "unavailable", "high demand", "overloaded"))
                if idx == 0 and is_spike:
                    retry_delay = 2.0 + random.uniform(0.2, 1.0)
                    if log_callback:
                        log_callback(
                            f"     ⏳ Gemini '{model_name}' 503 high-demand spike — retrying once in {retry_delay:.1f}s..."
                        )
                    time.sleep(retry_delay)
                    try:
                        return self._call_gemini(
                            system_prompt=system_prompt,
                            user_text=user_text,
                            image_bytes=image_bytes,
                            mime_type=mime_type,
                            expect_json=expect_json,
                            model_override=model_name,
                        )
                    except Exception as ge_retry:
                        last_err = ge_retry
                        low = str(ge_retry).lower()
                        is_spike = any(tok in low for tok in ("503", "unavailable", "high demand", "overloaded"))
                can_try_next = idx + 1 < len(candidates) and (
                    is_spike or any(tok in low for tok in ("404", "not_found", "resource_exhausted", "429"))
                )
                if can_try_next:
                    if log_callback:
                        log_callback(f"     ↳ Falling back to Gemini '{candidates[idx + 1]}'...")
                    continue
                raise
        raise last_err or RuntimeError("All Gemini models unavailable")

    def generate_json_text(
        self,
        system_prompt: str,
        user_prompt: str,
        log_callback=None,
    ) -> Tuple[Optional[Dict[str, Any]], str]:
        """
        Try free-tier text providers in priority order:
        Groq -> Gemini -> NVIDIA NIM -> GitHub Models -> OpenRouter :free.
        Returns (parsed_json_or_None, provider_name).
        """
        providers = self.available_text_providers()
        if not providers:
            return None, "offline_fallback"

        for provider in providers:
            self._throttle(log_callback=log_callback)
            t0 = time.monotonic()
            model_label = {
                "groq": self.groq_model,
                "gemini": self.gemini_model,
                "nvidia": self.nvidia_text_model,
                "github": self.github_text_model,
                "openrouter": self.openrouter_text_model,
            }.get(provider, provider)
            if log_callback:
                log_callback(f"     ↳ Calling '{provider}' (model={model_label}, timeout={self.timeout_sec}s)...")
            try:
                if provider == "groq":
                    raw = self._call_openai_compat_candidates(
                        endpoint="https://api.groq.com/openai/v1/chat/completions",
                        api_key=self.groq_key,
                        models=_dedupe_models(self.groq_model, "openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"),
                        system_prompt=system_prompt,
                        user_content=user_prompt,
                        expect_json=True,
                    )
                elif provider == "gemini":
                    raw = self._call_gemini_with_fallbacks(
                        system_prompt=system_prompt,
                        user_text=user_prompt,
                        image_bytes=None,
                        expect_json=True,
                        log_callback=log_callback,
                    )
                elif provider == "nvidia":
                    raw = self._call_openai_compat_candidates(
                        endpoint="https://integrate.api.nvidia.com/v1/chat/completions",
                        api_key=self.nvidia_key,
                        models=_dedupe_models(self.nvidia_text_model, "qwen/qwen3.8-27b", "nvidia/nemotron-3.5-super-vl-120b-a12b"),
                        system_prompt=system_prompt,
                        user_content=user_prompt,
                        expect_json=False,
                    )
                elif provider == "github":
                    raw = self._call_openai_compat_candidates(
                        endpoint="https://models.github.ai/inference/chat/completions",
                        api_key=self.github_key,
                        models=_dedupe_models(self.github_text_model, "openai/gpt-4o-mini"),
                        system_prompt=system_prompt,
                        user_content=user_prompt,
                        expect_json=True,
                    )
                elif provider == "openrouter":
                    raw = self._call_openai_compat_candidates(
                        endpoint="https://openrouter.ai/api/v1/chat/completions",
                        api_key=self.openrouter_key,
                        models=_dedupe_models(self.openrouter_text_model, "openrouter/free"),
                        system_prompt=system_prompt,
                        user_content=user_prompt,
                        expect_json=True,
                        extra_headers={"HTTP-Referer": "https://localhost", "X-Title": "MicrostockGenerator"},
                    )
                else:
                    continue

                try:
                    parsed = json.loads(_extract_json_block(raw))
                except json.JSONDecodeError as je:
                    if log_callback:
                        log_callback(f"     ⚠️ '{provider}' returned invalid JSON ({je}). Trying next fallback without disabling provider...")
                    continue
                self._record_success(provider)
                if log_callback:
                    log_callback(f"     ↳ Response from '{provider}' in {time.monotonic() - t0:.1f}s ✅")
                return parsed, provider

            except Exception as e:
                err_safe = redact_secrets(str(e))
                if log_callback:
                    log_callback(f"     ⚠️ '{provider}' failed after {time.monotonic() - t0:.1f}s ({err_safe}). Trying next fallback...")
                self._record_failure(provider, err_safe, log_callback=log_callback)
                continue

        return None, "all_failed"

    def analyze_image_json(
        self,
        image_bytes: bytes,
        system_prompt: str,
        user_prompt: str,
        mime_type: str = "image/jpeg",
        log_callback=None,
        gemini_model: Optional[str] = None,
    ) -> Tuple[Optional[Dict[str, Any]], str]:
        """
        Try free-tier Vision providers in priority order:
        Gemini Flash/Lite -> Groq Vision -> NVIDIA NIM -> GitHub Models -> OpenRouter :free.
        Returns (parsed_json_or_None, provider_name).
        """
        providers = self.available_vision_providers()
        if not providers:
            return None, "offline_fallback"

        b64 = base64.b64encode(image_bytes).decode("ascii")
        openai_vision_content = [
            {"type": "text", "text": user_prompt},
            {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
        ]

        for provider in providers:
            self._throttle(log_callback=log_callback)
            t0 = time.monotonic()
            model_label = {
                "gemini": gemini_model or self.gemini_model,
                "groq": self.groq_vision_model,
                "nvidia": self.nvidia_vision_model,
                "github": self.github_vision_model,
                "openrouter": self.openrouter_vision_model,
            }.get(provider, provider)
            if log_callback:
                log_callback(f"     ↳ Calling vision '{provider}' (model={model_label}, timeout={self.timeout_sec}s)...")
            try:
                if provider == "gemini":
                    raw = self._call_gemini_with_fallbacks(
                        system_prompt=system_prompt,
                        user_text=user_prompt,
                        image_bytes=image_bytes,
                        mime_type=mime_type,
                        expect_json=True,
                        log_callback=log_callback,
                        primary_model=gemini_model,
                    )
                elif provider == "groq":
                    raw = self._call_openai_compat_candidates(
                        endpoint="https://api.groq.com/openai/v1/chat/completions",
                        api_key=self.groq_key,
                        models=_dedupe_models(self.groq_vision_model, "qwen/qwen3.8-27b"),
                        system_prompt=system_prompt,
                        user_content=openai_vision_content,
                        expect_json=True,
                    )
                elif provider == "nvidia":
                    raw = self._call_openai_compat_candidates(
                        endpoint="https://integrate.api.nvidia.com/v1/chat/completions",
                        api_key=self.nvidia_key,
                        models=_dedupe_models(
                            self.nvidia_vision_model,
                            "nvidia/nemotron-3.5-super-vl-120b-a12b",
                            "google/gemma-4-31b-it",
                            "meta/llama-3.2-90b-vision-instruct",
                        ),
                        system_prompt=system_prompt,
                        user_content=openai_vision_content,
                        expect_json=False,
                    )
                elif provider == "github":
                    raw = self._call_openai_compat_candidates(
                        endpoint="https://models.github.ai/inference/chat/completions",
                        api_key=self.github_key,
                        models=_dedupe_models(self.github_vision_model, "openai/gpt-4o-mini", "openai/gpt-4o"),
                        system_prompt=system_prompt,
                        user_content=openai_vision_content,
                        expect_json=True,
                    )
                elif provider == "openrouter":
                    raw = self._call_openai_compat_candidates(
                        endpoint="https://openrouter.ai/api/v1/chat/completions",
                        api_key=self.openrouter_key,
                        models=_dedupe_models(
                            self.openrouter_vision_model,
                            "openrouter/free",
                            "nvidia/nemotron-3.5-super-vl:free",
                            "google/gemma-4-31b-it:free",
                            "google/gemma-4-26b-a4b-it:free",
                            "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
                        ),
                        system_prompt=system_prompt,
                        user_content=openai_vision_content,
                        expect_json=False,
                        extra_headers={"HTTP-Referer": "https://localhost", "X-Title": "MicrostockGenerator"},
                    )
                else:
                    continue

                try:
                    parsed = json.loads(_extract_json_block(raw))
                except json.JSONDecodeError as je:
                    if log_callback:
                        log_callback(f"     ⚠️ Vision '{provider}' returned invalid JSON ({je}). Trying next fallback without disabling provider...")
                    continue
                self._record_success(provider)
                if log_callback:
                    log_callback(f"     ↳ Vision response from '{provider}' in {time.monotonic() - t0:.1f}s ✅")
                return parsed, provider

            except Exception as e:
                err_safe = redact_secrets(str(e))
                if log_callback:
                    log_callback(f"     ⚠️ Vision '{provider}' failed after {time.monotonic() - t0:.1f}s ({err_safe}). Trying next fallback...")
                self._record_failure(provider, err_safe, log_callback=log_callback)
                continue

        return None, "all_failed"
