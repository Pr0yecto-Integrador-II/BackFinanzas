import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from app.modules.attachments.api.deps import (
    get_delete_attachment,
    get_download_attachment,
    get_download_thumbnail,
    get_list_attachments,
    get_search_attachments,
    get_upload_attachment,
    get_upload_thumbnail,
)
from app.modules.attachments.api.schemas import (
    AttachmentOut,
    ErrorOut,
    SearchHitOut,
    SearchParams,
)
from app.modules.attachments.application.delete import DeleteAttachment
from app.modules.attachments.application.download import DownloadAttachment, DownloadThumbnail
from app.modules.attachments.application.queries import ListAttachments, SearchAttachments
from app.modules.attachments.application.thumbnail import UploadThumbnail
from app.modules.attachments.application.upload import UploadAttachment
from app.modules.attachments.domain.entities import Attachment, FileContent
from app.modules.attachments.domain.errors import AttachmentTooLargeError, ThumbnailTooLargeError
from app.modules.auth.api.deps import CurrentUserId, SettingsDep
from app.shared.errors import DomainError

router = APIRouter(tags=["attachments"])

_IMAGE_BODY = {
    "image/jpeg": {"schema": {"type": "string", "format": "binary"}},
    "image/png": {"schema": {"type": "string", "format": "binary"}},
    "image/webp": {"schema": {"type": "string", "format": "binary"}},
}
_JPEG_BODY = {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}}


def _error(description: str) -> dict[str, Any]:
    return {"model": ErrorOut, "description": description}


_UNAUTHORIZED = _error("Sesión ausente o vencida.")
_NOT_FOUND = _error("No existe o no es tuyo (ATTACHMENT_NOT_FOUND, TRANSACTION_NOT_FOUND).")
_NO_STORE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}


async def _read_limited(request: Request, limit: int, too_large: DomainError) -> bytes:
    """Lee el cuerpo sin pasar del máximo: rechaza antes de acumular una imagen enorme."""
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > limit:
        raise too_large
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > limit:
            raise too_large
    return bytes(data)


def _out(attachment: Attachment) -> AttachmentOut:
    return AttachmentOut(
        id=attachment.id,
        transaction_id=attachment.transaction_id,
        content_type=attachment.content_type,
        size_bytes=attachment.size_bytes,
        indexed=attachment.indexed,
        has_thumbnail=attachment.has_thumbnail,
        created_at=attachment.created_at,
    )


def _file(content: FileContent) -> Response:
    return Response(content=content.data, media_type=content.content_type, headers=_NO_STORE)


@router.post(
    "/transactions/{transaction_id}/attachments",
    response_model=AttachmentOut,
    status_code=201,
    responses={
        200: {
            "model": AttachmentOut,
            "description": "La foto ya estaba guardada (reintento con el mismo `X-Attachment-Id`).",
        },
        401: _UNAUTHORIZED,
        404: _NOT_FOUND,
        413: _error("La foto supera el tamaño máximo (ATTACHMENT_TOO_LARGE)."),
        415: _error("No es JPEG, PNG ni WebP (UNSUPPORTED_ATTACHMENT, EMPTY_ATTACHMENT)."),
        422: _error(
            "Tope de fotos por movimiento (ATTACHMENT_LIMIT_REACHED) o id en uso "
            "(ATTACHMENT_ID_IN_USE)."
        ),
    },
    summary="Adjuntar la foto de un comprobante a un movimiento",
    description=(
        "El cuerpo es la imagen cruda (`Content-Type: image/jpeg`, `image/png` o `image/webp`) y "
        "`X-Attachment-Id` es el UUID que genera el cliente: reintentar con el mismo id no "
        "duplica la foto (responde 200 en vez de 201). La foto se guarda en el servidor y se "
        "intenta leer su texto y etiquetas para el buscador; si eso falla la foto se guarda "
        "igual y `indexed` es false (HU26)."
    ),
    openapi_extra={"requestBody": {"required": True, "content": _IMAGE_BODY}},
)
async def upload_attachment(
    transaction_id: uuid.UUID,
    request: Request,
    response: Response,
    user_id: CurrentUserId,
    settings: SettingsDep,
    attachment_id: Annotated[
        uuid.UUID, Header(alias="X-Attachment-Id", description="UUID de la foto, del cliente.")
    ],
    use_case: Annotated[UploadAttachment, Depends(get_upload_attachment)],
) -> AttachmentOut:
    data = await _read_limited(request, settings.attachment_max_bytes, AttachmentTooLargeError())
    content_type = request.headers.get("content-type", "")
    result = await use_case.execute(user_id, transaction_id, attachment_id, data, content_type)
    if not result.created:
        response.status_code = 200
    return _out(result.attachment)


@router.get(
    "/transactions/{transaction_id}/attachments",
    response_model=list[AttachmentOut],
    responses={401: _UNAUTHORIZED, 404: _NOT_FOUND},
    summary="Listar las fotos de un movimiento",
)
async def list_attachments(
    transaction_id: uuid.UUID,
    user_id: CurrentUserId,
    response: Response,
    use_case: Annotated[ListAttachments, Depends(get_list_attachments)],
) -> list[AttachmentOut]:
    attachments = await use_case.execute(user_id, transaction_id)
    response.headers["Cache-Control"] = "private, no-store"
    return [_out(a) for a in attachments]


# Debe ir antes de `/attachments/{attachment_id}`: si no, "search" se leería como un id.
@router.get(
    "/attachments/search",
    response_model=list[SearchHitOut],
    responses={
        401: _UNAUTHORIZED,
        422: _error("Búsqueda sin palabras útiles (INVALID_SEARCH_QUERY) o `q` fuera de límites."),
    },
    summary="Buscar comprobantes por texto o etiquetas",
    description=(
        "Busca en el texto leído de las fotos y en sus etiquetas; entiende palabras en español "
        "(«restaurante»). Devuelve como máximo 50 coincidencias, de la más reciente a la más "
        "antigua, y solo de las fotos del usuario (HU27)."
    ),
)
async def search_attachments(
    user_id: CurrentUserId,
    params: Annotated[SearchParams, Query()],
    response: Response,
    use_case: Annotated[SearchAttachments, Depends(get_search_attachments)],
) -> list[SearchHitOut]:
    hits = await use_case.execute(user_id, params.q)
    response.headers["Cache-Control"] = "private, no-store"
    return [
        SearchHitOut(attachment_id=h.attachment_id, transaction_id=h.transaction_id) for h in hits
    ]


@router.get(
    "/attachments/{attachment_id}",
    response_class=Response,
    responses={
        200: {"description": "Los bytes de la foto.", "content": _IMAGE_BODY},
        401: _UNAUTHORIZED,
        404: _NOT_FOUND,
    },
    summary="Descargar la foto",
    description="Solo el dueño. `Cache-Control: private, no-store` (HU26).",
)
async def download_attachment(
    attachment_id: uuid.UUID,
    user_id: CurrentUserId,
    use_case: Annotated[DownloadAttachment, Depends(get_download_attachment)],
) -> Response:
    return _file(await use_case.execute(user_id, attachment_id))


@router.put(
    "/attachments/{attachment_id}/thumbnail",
    response_model=AttachmentOut,
    responses={
        401: _UNAUTHORIZED,
        404: _NOT_FOUND,
        413: _error("La miniatura supera el tamaño máximo (THUMBNAIL_TOO_LARGE)."),
        415: _error("No es JPEG (UNSUPPORTED_ATTACHMENT, EMPTY_ATTACHMENT)."),
    },
    summary="Subir la miniatura de la foto",
    description=(
        "El cuerpo es una imagen JPEG pequeña (máx. 200 KB) que genera el navegador. Subirla de "
        "nuevo la reemplaza (HU26)."
    ),
    openapi_extra={"requestBody": {"required": True, "content": _JPEG_BODY}},
)
async def upload_thumbnail(
    attachment_id: uuid.UUID,
    request: Request,
    user_id: CurrentUserId,
    settings: SettingsDep,
    use_case: Annotated[UploadThumbnail, Depends(get_upload_thumbnail)],
) -> AttachmentOut:
    data = await _read_limited(
        request, settings.attachment_thumbnail_max_bytes, ThumbnailTooLargeError()
    )
    return _out(await use_case.execute(user_id, attachment_id, data))


@router.get(
    "/attachments/{attachment_id}/thumbnail",
    response_class=Response,
    responses={
        200: {"description": "La miniatura JPEG.", "content": _JPEG_BODY},
        401: _UNAUTHORIZED,
        404: _NOT_FOUND,
    },
    summary="Descargar la miniatura de la foto",
    description="Solo el dueño. 404 si la foto aún no tiene miniatura (HU26).",
)
async def download_thumbnail(
    attachment_id: uuid.UUID,
    user_id: CurrentUserId,
    use_case: Annotated[DownloadThumbnail, Depends(get_download_thumbnail)],
) -> Response:
    return _file(await use_case.execute(user_id, attachment_id))


@router.delete(
    "/attachments/{attachment_id}",
    status_code=204,
    responses={401: _UNAUTHORIZED, 404: _NOT_FOUND},
    summary="Eliminar la foto",
    description=(
        "Elimina de verdad el archivo y su miniatura del servidor y deja la fila marcada como "
        "borrada. Repetirlo sobre una foto ya eliminada no falla (HU26)."
    ),
)
async def delete_attachment(
    attachment_id: uuid.UUID,
    user_id: CurrentUserId,
    use_case: Annotated[DeleteAttachment, Depends(get_delete_attachment)],
) -> Response:
    await use_case.execute(user_id, attachment_id)
    return Response(status_code=204)
