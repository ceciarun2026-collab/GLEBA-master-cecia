"""Validacion de HTTP Basic Auth para la API expuesta a SAP."""

import base64
import binascii
import secrets
from typing import Callable

from fastapi import HTTPException, Request, status


def verify_basic_auth(request: Request, expected_username: str, expected_password: str) -> None:
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header",
            headers={"WWW-Authenticate": "Basic"},
        )

    try:
        scheme, encoded_credentials = auth_header.split(" ", 1)
        if scheme.lower() != "basic" or not encoded_credentials:
            raise ValueError
        decoded_credentials = base64.b64decode(encoded_credentials, validate=True).decode("utf-8")
        username, password = decoded_credentials.split(":", 1)
    except (ValueError, binascii.Error, UnicodeDecodeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Basic"},
        ) from None

    if not (
        secrets.compare_digest(username, expected_username)
        and secrets.compare_digest(password, expected_password)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Basic"},
        )


def build_basic_auth_dependency(expected_username: str, expected_password: str) -> Callable[[Request], None]:
    def dependency(request: Request) -> None:
        verify_basic_auth(request, expected_username, expected_password)

    return dependency
