import os
import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, ConfigDict, StrictStr, StringConstraints

router = APIRouter()
basic_auth = HTTPBasic()

NonEmptyString = Annotated[str, StringConstraints(min_length=1)]


class SapInputBase(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    cuit: StrictStr
    batchId: NonEmptyString
    importationDate: NonEmptyString
    elaborationDate: NonEmptyString
    expirationDate: NonEmptyString
    amount: NonEmptyString
    plantId: NonEmptyString
    depositId: NonEmptyString


class SapInputProductId(SapInputBase):
    productId: NonEmptyString
    unitId: NonEmptyString


class SapInputProductCodeId(SapInputBase):
    productCodeId: NonEmptyString


SapRequest = Annotated[
    SapInputProductId | SapInputProductCodeId,
    __import__("pydantic").Field(union_mode="left_to_right"),
]


def verify_basic_auth(
    credentials: Annotated[HTTPBasicCredentials, Depends(basic_auth)],
) -> str:
    expected_username = os.getenv("SAP_API_USERNAME")
    expected_password = os.getenv("SAP_API_PASSWORD")

    # Si no están configuradas las credenciales, falla de forma cerrada.
    if not expected_username or not expected_password:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="La autenticación de la API no está configurada.",
        )

    username_ok = secrets.compare_digest(
        credentials.username.encode("utf-8"),
        expected_username.encode("utf-8"),
    )
    password_ok = secrets.compare_digest(
        credentials.password.encode("utf-8"),
        expected_password.encode("utf-8"),
    )

    if not (username_ok and password_ok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales incorrectas.",
            headers={"WWW-Authenticate": "Basic"},
        )

    return credentials.username


@router.get("/health")
def health(
    _username: Annotated[str, Depends(verify_basic_auth)],
):
    return {"status": "ok"}


@router.post("/importaciones/actualizar")
def create_execution(
    request: SapRequest,
    _username: Annotated[str, Depends(verify_basic_auth)],
):
    if isinstance(request, SapInputProductId):
        event_type: Literal["productId"] | Literal["productCodeId"] = "productId"
    else:
        event_type = "productCodeId"

    return {
        "status": "received",
        "event_type": event_type,
    }