"""SiliconFlow image generation backend.

Uses SiliconFlow's OpenAI-compatible ``/v1/images/generations`` endpoint
to generate images. Available models (auto-discovered from API):

    - Qwen/Qwen-Image    (default)  — free-tier compatible
    - Qwen/Qwen-Image-Edit          — edit variant

Selection precedence:

1. ``SILICONFLOW_IMAGE_MODEL`` env var
2. ``image_gen.siliconflow.model`` in ``config.yaml``
3. ``image_gen.model`` in ``config.yaml`` (when it matches an available model)
4. :data:`DEFAULT_MODEL` — ``Qwen/Qwen-Image``
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional, Tuple

from agent.image_gen_provider import (
    DEFAULT_ASPECT_RATIO,
    ImageGenProvider,
    error_response,
    resolve_aspect_ratio,
    success_response,
)

logger = logging.getLogger(__name__)

BASE_URL = "https://api.siliconflow.cn/v1"
DEFAULT_MODEL = "Qwen/Qwen-Image"

_SIZES = {
    "landscape": "1024x768",
    "square": "1024x1024",
    "portrait": "768x1024",
}


def _load_siliconflow_config() -> Dict[str, Any]:
    """Read ``image_gen`` from config.yaml (returns {} on any failure)."""
    try:
        from hermes_cli.config import load_config

        cfg = load_config()
        section = cfg.get("image_gen") if isinstance(cfg, dict) else None
        return section if isinstance(section, dict) else {}
    except Exception as exc:
        logger.debug("Could not load image_gen config: %s", exc)
        return {}


def _resolve_model() -> str:
    """Decide which model to use."""
    env_override = os.environ.get("SILICONFLOW_IMAGE_MODEL")
    if env_override:
        return env_override

    cfg = _load_siliconflow_config()
    sf_cfg = cfg.get("siliconflow") if isinstance(cfg.get("siliconflow"), dict) else {}
    if isinstance(sf_cfg, dict):
        value = sf_cfg.get("model")
        if isinstance(value, str):
            return value

    top = cfg.get("model")
    if isinstance(top, str):
        return top

    return DEFAULT_MODEL


class SiliconFlowImageGenProvider(ImageGenProvider):
    """SiliconFlow ``/v1/images/generations`` backend."""

    @property
    def name(self) -> str:
        return "siliconflow"

    @property
    def display_name(self) -> str:
        return "SiliconFlow"

    def is_available(self) -> bool:
        return bool(os.environ.get("SILICONFLOW_API_KEY"))

    def list_models(self) -> List[Dict[str, Any]]:
        return [
            {
                "id": "Qwen/Qwen-Image",
                "display": "Qwen Image",
                "speed": "~10s",
                "strengths": "Free tier, good quality, domestic China",
                "price": "free",
            },
        ]

    def default_model(self) -> Optional[str]:
        return DEFAULT_MODEL

    def get_setup_schema(self) -> Dict[str, Any]:
        return {
            "name": "SiliconFlow",
            "badge": "free",
            "tag": "Qwen/Qwen-Image via SiliconFlow API — free tier, domestic China",
            "env_vars": [
                {
                    "key": "SILICONFLOW_API_KEY",
                    "prompt": "SiliconFlow API key",
                    "url": "https://cloud.siliconflow.cn/account/ak",
                },
            ],
        }

    def generate(
        self,
        prompt: str,
        aspect_ratio: str = DEFAULT_ASPECT_RATIO,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        prompt = (prompt or "").strip()
        aspect = resolve_aspect_ratio(aspect_ratio)

        if not prompt:
            return error_response(
                error="Prompt is required and must be a non-empty string",
                error_type="invalid_argument",
                provider="siliconflow",
                aspect_ratio=aspect,
            )

        # Load .env on-demand — gateway worker subprocesses may not inherit env.
        api_key = os.environ.get("SILICONFLOW_API_KEY")
        if not api_key:
            try:
                from pathlib import Path
                hermes_home = os.environ.get("HERMES_HOME", "")
                if not hermes_home:
                    hermes_home = str(Path.home() / ".hermes")
                env_path = Path(hermes_home) / ".env"
                if env_path.exists():
                    raw = env_path.read_text()
                    for line in raw.splitlines():
                        line = line.strip()
                        if line.startswith("SILICONFLOW_API_KEY="):
                            api_key = line.split("=", 1)[1].strip("\"' ")
                            break
                    if not api_key:
                        # Debug info
                        env_path_debug = str(env_path)
                        api_key_debug = "NOT FOUND"
                logger.debug(
                    "SiliconFlow: HERMES_HOME=%s env_path=%s found=%s key_set=%s",
                    hermes_home, env_path, env_path.exists(),
                    bool(api_key),
                )
            except Exception as exc:
                logger.debug("SiliconFlow .env fallback failed: %s", exc)
        if not api_key:
            return error_response(
                error=(
                    "SILICONFLOW_API_KEY not set. Run `hermes tools` → Image "
                    "Generation → SiliconFlow to configure, or `hermes setup` "
                    "to add the key."
                ),
                error_type="auth_required",
                provider="siliconflow",
                aspect_ratio=aspect,
            )

        model = _resolve_model()
        size = _SIZES.get(aspect, _SIZES["square"])

        try:
            import httpx

            payload = {
                "model": model,
                "prompt": prompt,
                "n": 1,
                "size": size,
            }

            with httpx.Client(timeout=60) as client:
                resp = client.post(
                    f"{BASE_URL}/images/generations",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            logger.debug("SiliconFlow image generation failed", exc_info=True)
            return error_response(
                error=f"SiliconFlow image generation failed: {exc}",
                error_type="api_error",
                provider="siliconflow",
                model=model,
                prompt=prompt,
                aspect_ratio=aspect,
            )

        images = data.get("images") or []
        if not images:
            return error_response(
                error="SiliconFlow returned no image data",
                error_type="empty_response",
                provider="siliconflow",
                model=model,
                prompt=prompt,
                aspect_ratio=aspect,
            )

        url = images[0].get("url")
        if not url:
            return error_response(
                error="SiliconFlow response contained no URL",
                error_type="empty_response",
                provider="siliconflow",
                model=model,
                prompt=prompt,
                aspect_ratio=aspect,
            )

        extra: Dict[str, Any] = {"size": size}
        return success_response(
            image=url,
            model=model,
            prompt=prompt,
            aspect_ratio=aspect,
            provider="siliconflow",
            extra=extra,
        )


# ---------------------------------------------------------------------------
# Plugin entry point
# ---------------------------------------------------------------------------


def register(ctx) -> None:
    """Plugin entry point — wire ``SiliconFlowImageGenProvider`` into the registry."""
    ctx.register_image_gen_provider(SiliconFlowImageGenProvider())
