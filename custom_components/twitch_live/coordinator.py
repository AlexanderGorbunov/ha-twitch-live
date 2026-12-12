"""Координатор опроса Twitch GraphQL."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

from aiohttp import ClientError

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_CLIENT_ID,
    CONF_LOGIN,
    CONF_SCAN_INTERVAL,
    DEFAULT_CLIENT_ID,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    GQL_URL,
    STREAM_QUERY,
    USER_AGENT,
)

_LOGGER = logging.getLogger(__name__)


class TwitchLiveCoordinator(DataUpdateCoordinator[dict[str, Any] | None]):
    """Опрашивает статус стрима через публичный GraphQL Twitch."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.login: str = entry.data[CONF_LOGIN]
        self.client_id: str = (
            entry.options.get(CONF_CLIENT_ID)
            or entry.data.get(CONF_CLIENT_ID)
            or DEFAULT_CLIENT_ID
        )
        self.display_name: str = entry.title or self.login
        interval = int(
            entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        )
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.login}",
            update_interval=timedelta(minutes=max(interval, 1)),
        )
        self._session = async_get_clientsession(hass)

    async def _async_update_data(self) -> dict[str, Any] | None:
        payload = {"query": STREAM_QUERY, "variables": {"login": self.login}}
        headers = {
            "Client-ID": self.client_id,
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        }
        try:
            async with asyncio.timeout(15):
                response = await self._session.post(
                    GQL_URL, json=payload, headers=headers
                )
                data = await response.json(content_type=None)
        except (TimeoutError, ClientError) as err:
            raise UpdateFailed(f"Ошибка запроса к Twitch: {err}") from err

        if response.status != 200:
            raise UpdateFailed(f"Twitch вернул HTTP {response.status}")

        if errors := data.get("errors"):
            message = errors[0].get("message") if isinstance(errors, list) else errors
            raise UpdateFailed(f"Twitch GraphQL: {message}")

        user = (data.get("data") or {}).get("user")
        if not user:
            raise UpdateFailed(f"Канал {self.login} не найден")

        self.display_name = user.get("displayName") or self.display_name
        stream = user.get("stream")
        if not stream or stream.get("type") != "live":
            return None

        settings = user.get("broadcastSettings") or {}
        game = stream.get("game") or {}
        return {
            "id": stream.get("id"),
            "viewers": stream.get("viewersCount"),
            "started_at": stream.get("createdAt"),
            "game": game.get("name"),
            "thumbnail": stream.get("previewImageURL"),
            "title": (settings.get("title") or "").strip() or None,
            "display_name": user.get("displayName"),
        }
