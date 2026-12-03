"""Errori di dominio con codice stabile e messaggio leggibile per l'utente."""


class DomainError(Exception):
    http_status = 422

    def __init__(self, code: str, message: str, http_status: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        if http_status is not None:
            self.http_status = http_status


class NotFound(DomainError):
    http_status = 404


class Conflict(DomainError):
    http_status = 409


class Forbidden(DomainError):
    http_status = 403
