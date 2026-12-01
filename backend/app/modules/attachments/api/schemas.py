import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class AttachmentOut(BaseModel):
    id: uuid.UUID
    transaction_id: uuid.UUID
    content_type: str = Field(description="`image/jpeg`, `image/png` o `image/webp`.")
    size_bytes: int
    indexed: bool = Field(
        description="False si la foto se guardó pero no se pudo leer su texto (no aparecerá en "
        "el buscador)."
    )
    has_thumbnail: bool
    created_at: datetime


class SearchHitOut(BaseModel):
    attachment_id: uuid.UUID
    transaction_id: uuid.UUID


class SearchParams(BaseModel):
    """Parámetros de la búsqueda: cualquier otro parámetro se rechaza."""

    model_config = ConfigDict(extra="forbid")

    q: Annotated[
        str,
        Field(
            min_length=1,
            max_length=100,
            description="Palabras a buscar en el texto y las etiquetas de los comprobantes.",
        ),
    ]


class ErrorOut(BaseModel):
    code: str
    message: str
