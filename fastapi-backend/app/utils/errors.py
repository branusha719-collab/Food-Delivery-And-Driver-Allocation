from fastapi import HTTPException


class ApiError(HTTPException):
    """HTTPException that also carries a machine-readable errorCode."""

    def __init__(self, status_code: int, message: str, error_code: str):
        super().__init__(status_code=status_code, detail=message)
        self.error_code = error_code
