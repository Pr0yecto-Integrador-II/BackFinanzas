from app.shared.errors import (
    DomainError,
    NotFoundError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)


class AttachmentNotFoundError(NotFoundError):
    """El comprobante no existe, es ajeno o ya se eliminó (HU26). HTTP 404."""

    message = "El comprobante no existe"

    @property
    def code(self) -> str:
        return "ATTACHMENT_NOT_FOUND"


class AttachmentFileMissingError(AttachmentNotFoundError):
    """La fila existe pero el archivo ya no está en el almacén. HTTP 404."""


class TransactionNotFoundError(NotFoundError):
    """El movimiento no existe, es ajeno o está eliminado (HU26). HTTP 404."""

    message = "El movimiento no existe"

    @property
    def code(self) -> str:
        return "TRANSACTION_NOT_FOUND"


class AttachmentTooLargeError(PayloadTooLargeError):
    """La foto supera el tamaño máximo (HU26). HTTP 413."""

    message = "La foto es demasiado grande"

    @property
    def code(self) -> str:
        return "ATTACHMENT_TOO_LARGE"


class ThumbnailTooLargeError(PayloadTooLargeError):
    """La miniatura supera el tamaño máximo (HU26). HTTP 413."""

    message = "La miniatura es demasiado grande"

    @property
    def code(self) -> str:
        return "THUMBNAIL_TOO_LARGE"


class UnsupportedAttachmentError(UnsupportedMediaTypeError):
    """El archivo no es una imagen JPEG, PNG o WebP (HU26). HTTP 415."""

    message = "Solo se admiten imágenes JPEG, PNG o WebP"

    @property
    def code(self) -> str:
        return "UNSUPPORTED_ATTACHMENT"


class EmptyAttachmentError(UnsupportedAttachmentError):
    """No llegó ninguna imagen. HTTP 415."""

    message = "No se recibió ninguna imagen"

    @property
    def code(self) -> str:
        return "EMPTY_ATTACHMENT"


class TooManyAttachmentsError(DomainError):
    """El movimiento ya tiene el máximo de fotos (HU26). HTTP 422."""

    message = "El movimiento ya tiene el máximo de fotos permitido"

    @property
    def code(self) -> str:
        return "ATTACHMENT_LIMIT_REACHED"


class AttachmentIdInUseError(DomainError):
    """El id de la foto ya lo usa otro comprobante (ajeno o eliminado). HTTP 422."""

    message = "Ese identificador de foto ya está en uso"

    @property
    def code(self) -> str:
        return "ATTACHMENT_ID_IN_USE"


class InvalidSearchQueryError(DomainError):
    """La búsqueda no tiene ninguna palabra útil (HU27). HTTP 422."""

    message = "Escribe al menos una palabra para buscar"

    @property
    def code(self) -> str:
        return "INVALID_SEARCH_QUERY"


class InvalidStorageKeyError(DomainError):
    """La clave de almacenamiento no es segura (p. ej. contiene `..`). HTTP 422."""

    message = "La clave de almacenamiento no es válida"

    @property
    def code(self) -> str:
        return "INVALID_STORAGE_KEY"
