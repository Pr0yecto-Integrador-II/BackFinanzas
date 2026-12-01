"""Detección del tipo real de una imagen, expuesta a otros módulos (p. ej. `attachments`)."""

from app.modules.vision.domain.entities import detect_image_type

__all__ = ["detect_image_type"]
