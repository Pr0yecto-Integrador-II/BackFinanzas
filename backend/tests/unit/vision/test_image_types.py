import uuid

import pytest

from app.modules.vision.application.analyze_image import AnalyzeImage
from app.modules.vision.application.image_types import detect_image_type
from app.modules.vision.domain.errors import UnsupportedImageError
from tests.unit.auth.fakes import FakeLimiter
from tests.unit.vision.fakes import JPEG, PNG, FakeAnalyzer

WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 16


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (JPEG, "image/jpeg"),
        (PNG, "image/png"),
        (WEBP, "image/webp"),
        (b"RIFF\x24\x00\x00\x00WAVEfmt ", None),  # otro contenedor RIFF
        (b"RIFF", None),
        (b"GIF89a", None),
        (b"", None),
    ],
)
def test_detecta_el_tipo_por_los_primeros_bytes(data: bytes, expected: str | None) -> None:
    assert detect_image_type(data) == expected


async def test_el_analisis_de_recibos_sigue_sin_aceptar_webp() -> None:
    analyzer, limiter = FakeAnalyzer(), FakeLimiter()
    with pytest.raises(UnsupportedImageError):
        await AnalyzeImage(analyzer, limiter, 1000).execute(uuid.uuid4(), WEBP, "image/webp")
    assert analyzer.calls == [] and limiter.counters == {}
