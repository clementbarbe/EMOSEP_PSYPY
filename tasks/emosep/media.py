"""Décodage des visages en mémoire, sans fenêtre ni accès OpenGL."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any

from core.errors import TaskConfigurationError


@dataclass
class Face:
    """Photo ou suite d'images RGB avec sa cadence native."""

    frames: list[Any]
    fps: float

    def frame_index(self, elapsed: float) -> int:
        """Maintient la dernière image du clip jusqu'à la fin du stimulus."""
        return min(int(max(0.0, elapsed) * self.fps), len(self.frames) - 1)


def decode(path: Path, height: int) -> Face:
    """Décode intégralement un fichier et conserve le rapport largeur/hauteur."""
    from PIL import Image

    if path.suffix == ".jpg":
        with Image.open(path) as image:
            size = (round(height * image.width / image.height), height)
            return Face([image.convert("RGB").resize(size, Image.Resampling.LANCZOS)], 0)

    import cv2

    video = cv2.VideoCapture(str(path))
    try:
        fps = video.get(cv2.CAP_PROP_FPS)
        expected = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
        if not video.isOpened() or not isfinite(fps) or fps <= 0 or expected < 2:
            raise TaskConfigurationError(f"Vidéo illisible : {path}")
        frames = []
        while True:
            ok, frame = video.read()
            if not ok:
                break
            h, w = frame.shape[:2]
            size = (round(height * w / h), height)
            resized = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
            frames.append(Image.fromarray(cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)))
        if len(frames) != expected:
            raise TaskConfigurationError(f"Décodage incomplet ({len(frames)}/{expected}) : {path}")
        return Face(frames, fps)
    finally:
        video.release()
