"""Decoupled asset processing utilities for 3D companion sprites."""

from __future__ import annotations

import json
from collections import deque
from pathlib import Path

from PIL import Image

from modules.companion.models import DEFAULT_ASSET_MANIFEST


def extract_transparent_sprite(
    src_path: Path,
    dst_path: Path,
    *,
    max_dim: int = 512,
    green_dominance: int = 42,
) -> Path:
    """Remove flat chroma-green background cleanly using edge-connected flood fill + spill suppression."""
    img = Image.open(src_path).convert("RGBA")
    w, h = img.size
    px = img.load()

    def is_bg_pixel(r: int, g: int, b: int) -> bool:
        return g > 90 and (g - max(r, b)) >= green_dominance

    visited = [[False] * w for _ in range(h)]
    queue: deque[tuple[int, int]] = deque()

    for x in range(w):
        for y in (0, h - 1):
            r, g, b, _ = px[x, y]
            if is_bg_pixel(r, g, b):
                visited[y][x] = True
                queue.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if not visited[y][x]:
                r, g, b, _ = px[x, y]
                if is_bg_pixel(r, g, b):
                    visited[y][x] = True
                    queue.append((x, y))

    while queue:
        cx, cy = queue.popleft()
        px[cx, cy] = (0, 0, 0, 0)
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx]:
                r, g, b, _ = px[nx, ny]
                if is_bg_pixel(r, g, b):
                    visited[ny][nx] = True
                    queue.append((nx, ny))

    # Clear enclosed chroma-green pockets (e.g., gaps between arm and torso)
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a > 0 and g > 135 and (g - max(r, b)) > max(68, green_dominance + 18):
                px[x, y] = (0, 0, 0, 0)

    # Edge green-spill suppression & soft feathering on neighbors of transparent pixels
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            has_trans_neighbor = any(
                px[nx, ny][3] == 0 for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
            )
            if has_trans_neighbor:
                # Clamp green spill to max(r, b) and soften alpha edge slightly
                new_g = min(g, max(r, b) + 12)
                diff = g - max(r, b)
                new_alpha = 180 if diff > 22 else a
                px[x, y] = (r, new_g, b, new_alpha)

    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
    img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(dst_path, "PNG")
    return dst_path


def write_asset_manifest(companion_assets_dir: Path) -> Path:
    """Write decoupled JSON manifest describing companion sprites and animation rates."""
    manifest = {
        state.value: {
            "filename": spec.filename,
            "fps_active": spec.fps_active,
            "fps_battery": spec.fps_battery,
            "exists": (companion_assets_dir / spec.filename).exists(),
        }
        for state, spec in DEFAULT_ASSET_MANIFEST.items()
    }
    manifest_path = companion_assets_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest_path
