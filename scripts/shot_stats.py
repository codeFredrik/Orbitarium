#!/usr/bin/env python3
"""Compute luminance, coverage, spread, and clipping stats for a PNG screenshot."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


def shot_stats(path: str | Path) -> dict[str, float]:
    """Compute Rec.709 luminance metrics for a screenshot PNG."""
    with Image.open(path) as image:
        rgb = np.asarray(image.convert("RGB"), dtype=np.float64)

    height, width = rgb.shape[:2]
    lum = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]

    mean_lum = float(np.mean(lum))
    lit = lum >= 24.0
    coverage = float(np.mean(lit))

    ys, xs = np.nonzero(lit)
    if xs.size > 0:
        x5, x95 = np.percentile(xs, [5, 95])
        y5, y95 = np.percentile(ys, [5, 95])
        x_spread = float((x95 - x5) / width)
        y_spread = float((y95 - y5) / height)
        weights = lum[ys, xs]
        total_weight = float(np.sum(weights))
        cx = float(np.sum(xs * weights) / total_weight / width) if total_weight > 0 else 0.0
        cy = float(np.sum(ys * weights) / total_weight / height) if total_weight > 0 else 0.0
    else:
        x_spread = 0.0
        y_spread = 0.0
        cx = 0.0
        cy = 0.0

    mid = width // 2
    left_lum = float(np.sum(lum[:, :mid]))
    right_lum = float(np.sum(lum[:, mid:]))
    lr_ratio = float(left_lum / right_lum) if right_lum > 0 else 0.0

    clipped = float(np.mean(lum >= 250.0))
    return {
        "mean_lum": round(mean_lum, 6),
        "coverage": round(coverage, 6),
        "x_spread": round(x_spread, 6),
        "y_spread": round(y_spread, 6),
        "cx": round(cx, 6),
        "cy": round(cy, 6),
        "lr_ratio": round(lr_ratio, 6),
        "clipped": round(clipped, 6),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help="PNG file path(s) to analyze")
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON file output path")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if len(args.paths) == 1:
        payload: dict[str, object] = shot_stats(args.paths[0])
    else:
        payload = {path.name: shot_stats(path) for path in args.paths}

    rendered = json.dumps(payload, indent=2)
    print(rendered)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(f"{rendered}\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
