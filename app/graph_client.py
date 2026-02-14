from __future__ import annotations

import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

import msal
import requests

from app.config import settings


class GraphClient:
    def __init__(self) -> None:
        self._cache_lock = threading.Lock()
        self._cache = msal.SerializableTokenCache()
        self._load_cache()
        self._app = msal.ConfidentialClientApplication(
            client_id=settings.ms_client_id,
            client_credential=settings.ms_client_secret,
            authority=settings.authority,
            token_cache=self._cache,
        )

    def _load_cache(self) -> None:
        path = settings.token_cache_path
        if path.exists():
            self._cache.deserialize(path.read_text(encoding="utf-8"))

    def _save_cache(self) -> None:
        if self._cache.has_state_changed:
            settings.token_cache_path.parent.mkdir(parents=True, exist_ok=True)
            settings.token_cache_path.write_text(self._cache.serialize(), encoding="utf-8")

    def build_auth_url(self, state: str) -> str:
        return self._app.get_authorization_request_url(
            scopes=settings.graph_scope,
            redirect_uri=settings.redirect_uri,
            state=state,
            prompt="select_account",
        )

    def acquire_token_by_code(self, code: str) -> dict:
        result = self._app.acquire_token_by_authorization_code(
            code=code,
            scopes=settings.graph_scope,
            redirect_uri=settings.redirect_uri,
        )
        with self._cache_lock:
            self._save_cache()
        return result

    def get_access_token(self) -> str:
        accounts = self._app.get_accounts()
        if not accounts:
            raise RuntimeError("No Microsoft account in token cache")

        result = self._app.acquire_token_silent(settings.graph_scope, account=accounts[0])
        if not result:
            raise RuntimeError("Failed to acquire token silently. Reconnect Microsoft account")

        with self._cache_lock:
            self._save_cache()

        token = result.get("access_token")
        if not token:
            raise RuntimeError(f"Token missing: {result.get('error_description', 'unknown error')}")
        return token

    def _headers(self, token: str, content_type: Optional[str] = None) -> dict:
        headers = {"Authorization": f"Bearer {token}"}
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def _request(self, method: str, url: str, token: str, **kwargs) -> requests.Response:
        response = requests.request(method, url, headers=self._headers(token, kwargs.pop("content_type", None)), timeout=30, **kwargs)
        return response

    def ensure_folder(self, folder_path: str) -> None:
        token = self.get_access_token()
        parts = [p for p in folder_path.strip("/").split("/") if p]
        parent_path = ""

        for part in parts:
            encoded_parent = parent_path
            url = f"{settings.graph_base}/me/drive/root:/{encoded_parent}/{part}" if encoded_parent else f"{settings.graph_base}/me/drive/root:/{part}"
            check = self._request("GET", url, token)
            if check.status_code == 200:
                parent_path = f"{encoded_parent}/{part}" if encoded_parent else part
                continue
            if check.status_code not in (404,):
                raise RuntimeError(f"Failed to check folder '{part}': {check.status_code} {check.text}")

            children_url = f"{settings.graph_base}/me/drive/root:/{encoded_parent}:/children" if encoded_parent else f"{settings.graph_base}/me/drive/root/children"
            payload = {
                "name": part,
                "folder": {},
                "@microsoft.graph.conflictBehavior": "replace",
            }
            created = self._request("POST", children_url, token, json=payload, content_type="application/json")
            if created.status_code not in (200, 201):
                raise RuntimeError(f"Failed to create folder '{part}': {created.status_code} {created.text}")
            parent_path = f"{encoded_parent}/{part}" if encoded_parent else part

    def put_file_content(self, onedrive_path: str, content: bytes, content_type: str = "application/octet-stream") -> None:
        token = self.get_access_token()
        path = onedrive_path.strip("/")
        url = f"{settings.graph_base}/me/drive/root:/{path}:/content"
        resp = self._request("PUT", url, token, data=content, content_type=content_type)
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"Upload failed '{onedrive_path}': {resp.status_code} {resp.text}")

    def get_file_text(self, onedrive_path: str) -> str:
        token = self.get_access_token()
        path = onedrive_path.strip("/")
        url = f"{settings.graph_base}/me/drive/root:/{path}:/content"
        resp = self._request("GET", url, token)
        if resp.status_code == 404:
            return ""
        if resp.status_code != 200:
            raise RuntimeError(f"Read failed '{onedrive_path}': {resp.status_code} {resp.text}")
        return resp.text


_slug_regex = re.compile(r"[^a-zA-Z0-9_-]+")


def sanitize_slug(value: str) -> str:
    value = value.strip().replace(" ", "_")
    value = _slug_regex.sub("", value)
    return value[:40] or "wine"


def make_image_filename(wine_name: str, ext: str = ".jpg") -> str:
    timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    slug = sanitize_slug(wine_name)
    return f"{timestamp}_{slug}{ext}"


def normalize_image_bytes(filename: str, raw: bytes) -> tuple[str, bytes, str]:
    ext = Path(filename).suffix.lower()
    if ext not in (".jpg", ".jpeg", ".png"):
        raise ValueError("photo must be jpg/jpeg/png")

    if ext == ".png":
        out_name_ext = ".png"
        mime = "image/png"
    else:
        out_name_ext = ".jpg"
        mime = "image/jpeg"

    return out_name_ext, raw, mime
