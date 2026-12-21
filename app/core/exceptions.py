"""Domain errors. Services raise them; app/main.py turns them into HTTP responses."""


class AppError(Exception):
    status_code = 400

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFoundError(AppError):
    status_code = 404


class ForbiddenError(AppError):
    status_code = 403


class ConflictError(AppError):
    status_code = 409


class AuthError(AppError):
    status_code = 401


class InvalidError(AppError):
    status_code = 422


class UnavailableError(AppError):
    status_code = 503
