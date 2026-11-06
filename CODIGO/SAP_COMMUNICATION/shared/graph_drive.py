"""Operaciones de renombre de archivos mediante Microsoft Graph Drive API."""

import base64
from pathlib import PurePosixPath
from urllib.parse import quote

import requests


class GraphDriveClient:
    def __init__(self, *, timeout: int = 30) -> None:
        self._timeout = timeout

    @staticmethod
    def encode_sharing_url(sharing_url: str) -> str:
        if not sharing_url or not sharing_url.strip():
            raise ValueError("one_drive_url no puede estar vacio")
        encoded = base64.b64encode(sharing_url.strip().encode("utf-8")).decode("ascii")
        encoded = encoded.rstrip("=").replace("/", "_").replace("+", "-")
        return f"u!{encoded}"
    

    @staticmethod
    def _headers(access_token: str) -> dict[str, str]:
        if not access_token:
            raise ValueError("El token de Graph es obligatorio")
        return {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }

    def rename_file_from_url(
        self,
        *,
        access_token: str,
        one_drive_url: str,
        new_base_name: str,
    ) -> dict:
        if not new_base_name or not new_base_name.isdigit():
            raise ValueError("El nombre SAP debe contener solo digitos")

        share_token = self.encode_sharing_url(one_drive_url)
        item_url = (
            "https://graph.microsoft.com/v1.0/shares/"
            f"{quote(share_token, safe='!_-')}/driveItem"
        )
        headers = self._headers(access_token)
        response = requests.get(item_url, headers=headers, timeout=self._timeout)
        response.raise_for_status()
        item = response.json()

        item_id = item.get("id")
        drive_id = (item.get("parentReference") or {}).get("driveId")
        current_name = item.get("name")
        if not item_id or not drive_id or not current_name or not item.get("file"):
            raise RuntimeError("Graph no devolvio un archivo DriveItem valido")

        extension = PurePosixPath(current_name).suffix
        if not extension:
            raise ValueError("El archivo de OneDrive no tiene extension")
        target_name = f"{new_base_name}{extension}"

        if current_name == target_name:
            return {
                **item,
                "name": target_name,
                "webUrl": item.get("webUrl") or one_drive_url,
            }

        update_url = (
            "https://graph.microsoft.com/v1.0/drives/"
            f"{quote(str(drive_id), safe='')}/items/{quote(str(item_id), safe='')}"
        )
        update_response = requests.patch(
            update_url,
            headers={**headers, "Content-Type": "application/json"},
            json={"name": target_name},
            timeout=self._timeout,
        )
        update_response.raise_for_status()
        updated_item = update_response.json()
        return {
            **updated_item,
            "name": updated_item.get("name", target_name),
            "webUrl": updated_item.get("webUrl") or item.get("webUrl") or one_drive_url,
        }
