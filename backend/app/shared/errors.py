class DomainError(Exception):
    """Error de regla de negocio. La API lo traduce a HTTP 422 con `code` y `message`."""

    message = "Error de validación."

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.message
        super().__init__(self.message)

    @property
    def code(self) -> str:
        return type(self).__name__


class UnauthorizedError(DomainError):
    """Falta de autenticación válida. La API responde HTTP 401."""


class TooManyRequestsError(DomainError):
    """Se superó un límite de intentos. La API responde HTTP 429."""


class ServiceUnavailableError(DomainError):
    """Un servicio externo necesario no está disponible. La API responde HTTP 503."""


class PayloadTooLargeError(DomainError):
    """El cuerpo enviado supera el tamaño permitido. La API responde HTTP 413."""


class UnsupportedMediaTypeError(DomainError):
    """El tipo de archivo enviado no es admitido. La API responde HTTP 415."""


class NotFoundError(DomainError):
    """El recurso no existe o no es del usuario (se responde igual). La API responde HTTP 404."""
