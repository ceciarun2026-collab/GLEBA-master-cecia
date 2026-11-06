"""Autenticación app-only contra Microsoft Graph."""

from dataclasses import dataclass

import requests


@dataclass(frozen=True, kw_only=True)
class AuthGraphConfig:
    tenant_id: str
    client_id: str
    client_secret: str


class AuthGraphClient:
    def __init__(self, config: AuthGraphConfig, *, timeout: int = 30) -> None:
        self._config = config
        self._timeout = timeout

    def get_access_token(self) -> str:
        url = (
            "https://login.microsoftonline.com/"
            f"{self._config.tenant_id}/oauth2/v2.0/token"
        )
        response = requests.post(
            url,
            data={
                "client_id": self._config.client_id,
                "client_secret": self._config.client_secret,
                "grant_type": "client_credentials",
                "scope": "https://graph.microsoft.com/.default",
            },
            timeout=self._timeout,
        )
        response.raise_for_status()
        token = response.json().get("access_token")
        if not token:
            raise RuntimeError("La respuesta de autenticación no contiene access_token")
        return token
