"""Local Ollama discovery, hardware-aware model selection, and streaming inference client."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass

import httpx

from core.resource_manager import HardwareProfile

logger = logging.getLogger("vortex.ai.ollama")


@dataclass(frozen=True, slots=True)
class OllamaModelInfo:
    name: str
    size_bytes: int
    parameter_size: str
    quantization: str
    fits_vram: bool
    is_vision: bool
    is_embedding: bool

    @property
    def size_gb(self) -> float:
        return round(self.size_bytes / (1024**3), 2)


@dataclass(frozen=True, slots=True)
class ModelRecommendation:
    model_tag: str
    role: str
    approx_size_gb: float
    rationale: str


class OllamaClient:
    """Offline-capable HTTP client for local Ollama server (never pulls large models silently)."""

    def __init__(self, base_url: str = "http://127.0.0.1:11434", timeout_sec: float = 60.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_sec

    def check_health(self, profile: HardwareProfile | None = None) -> tuple[bool, list[OllamaModelInfo], str]:
        """Query local Ollama /api/tags gracefully without raising on offline daemon."""
        try:
            with httpx.Client(timeout=2.5, trust_env=False) as client:
                resp = client.get(f"{self._base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            return False, [], f"Ollama unreachable at {self._base_url}: {exc}"

        vram_mib = profile.gpu_vram_total_mib if profile else 4096
        # Leave ~800 MiB headroom for Windows DWM + PySide6 + apps
        safe_vram_bytes = max(1024, vram_mib - 800) * 1024 * 1024

        models: list[OllamaModelInfo] = []
        for item in data.get("models", []):
            name = str(item.get("name", ""))
            size_b = int(item.get("size", 0))
            details = item.get("details", {}) or {}
            param_sz = str(details.get("parameter_size", "unknown"))
            quant = str(details.get("quantization_level", "unknown"))
            lower_n = name.lower()
            is_embed = any(k in lower_n for k in ("embed", "minilm", "bge"))
            is_vision = any(k in lower_n for k in ("llava", "vision", "moondream", "minicpm-v"))
            fits = size_b <= safe_vram_bytes if size_b > 0 else True
            models.append(
                OllamaModelInfo(
                    name=name,
                    size_bytes=size_b,
                    parameter_size=param_sz,
                    quantization=quant,
                    fits_vram=fits,
                    is_vision=is_vision,
                    is_embedding=is_embed,
                )
            )
        return True, models, "Connected"

    def recommend_models_for_hardware(self, profile: HardwareProfile) -> list[ModelRecommendation]:
        """Select compact quantized models suited to host VRAM, RAM, and disk space."""
        vram = profile.gpu_vram_total_mib
        recs: list[ModelRecommendation] = []
        if vram <= 4500:
            recs.extend(
                [
                    ModelRecommendation(
                        "qwen2.5:3b",
                        "Primary Chat & Planning (Q4)",
                        1.9,
                        f"Fits comfortably inside {vram} MiB VRAM with headroom for VS Code & Windows.",
                    ),
                    ModelRecommendation(
                        "llama3.2:3b",
                        "Fast General Assistant (Q4)",
                        2.0,
                        "Fast local reasoning within 4 GB VRAM budget.",
                    ),
                    ModelRecommendation(
                        "moondream:latest",
                        "Lightweight Vision (Optional)",
                        1.7,
                        "Compact VLM suited for 4 GB VRAM laptops.",
                    ),
                    ModelRecommendation(
                        "nomic-embed-text:latest",
                        "Local Embeddings",
                        0.27,
                        "Tiny embedding model for semantic memory search.",
                    ),
                ]
            )
        else:
            recs.extend(
                [
                    ModelRecommendation(
                        "qwen2.5:7b", "Primary Chat & Coding", 4.7, "Higher VRAM budget available."
                    ),
                    ModelRecommendation("nomic-embed-text:latest", "Local Embeddings", 0.27, "Semantic search."),
                ]
            )
        return recs

    def select_best_available_chat_model(self, models: list[OllamaModelInfo]) -> OllamaModelInfo | None:
        """Pick smallest/best-fitting local chat model automatically from installed models."""
        chat_candidates = [m for m in models if not m.is_embedding]
        if not chat_candidates:
            return None
        fitting = [m for m in chat_candidates if m.fits_vram]
        pool = fitting or chat_candidates
        # Prefer largest model that still fits safely inside VRAM headroom
        return sorted(pool, key=lambda m: m.size_bytes, reverse=True)[0]

    def stream_chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.4,
    ) -> Iterator[str]:
        """Stream assistant tokens from Ollama /api/chat."""
        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": temperature},
        }
        stream_timeout = httpx.Timeout(connect=5.0, read=max(self._timeout, 150.0), write=15.0, pool=5.0)
        with httpx.Client(timeout=stream_timeout, trust_env=False) as client:
            with client.stream("POST", f"{self._base_url}/api/chat", json=payload) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line:
                        continue
                    chunk = json.loads(line)
                    msg = chunk.get("message") or {}
                    token = msg.get("content", "")
                    if token:
                        yield str(token)
                    if chunk.get("done"):
                        break

    def embed_text(self, model: str, text: str) -> list[float] | None:
        try:
            with httpx.Client(timeout=10.0, trust_env=False) as client:
                resp = client.post(
                    f"{self._base_url}/api/embeddings",
                    json={"model": model, "prompt": text},
                )
                resp.raise_for_status()
                emb = resp.json().get("embedding")
                return list(emb) if isinstance(emb, list) else None
        except Exception as exc:
            logger.warning("Ollama embedding failed for %s: %s", model, exc)
            return None
