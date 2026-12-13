"""Координатор опроса Twitch GraphQL."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from aiohttp import ClientError

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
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

STORAGE_VERSION = 1
MAX_GAMES = 20


class TwitchLiveCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Опрашивает статус стрима через публичный GraphQL Twitch."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.login: str = entry.data[CONF_LOGIN]
        self.client_id: str = (
            entry.options.get(CONF_CLIENT_ID)
            or entry.data.get(CONF_CLIENT_ID)
            or DEFAULT_CLIENT_ID
        )
        self.display_name: str = entry.title or self.login
        interval = int(entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.login}",
            update_interval=timedelta(minutes=max(interval, 1)),
        )
        self._session = async_get_clientsession(hass)
        self._store: Store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{self.login}")
        self._history: dict[str, Any] = {}
        self._was_live = False

    async def async_load_history(self) -> None:
        """Загрузить последние известные данные (переживают рестарт)."""
        data = await self._store.async_load()
        if isinstance(data, dict):
            self._history = data

    def _save(self) -> None:
        self._store.async_delay_save(lambda: self._history, 5)

    def _remember_live(
        self, stream: dict[str, Any], title: str | None
    ) -> None:
        """Обновить историю: список игр текущего стрима, заголовок и т.п."""
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        stream_id = stream.get("id")
        game = ((stream.get("game") or {}).get("name")) or None

        changed = False
        if stream_id != self._history.get("stream_id"):
            # Новый стрим — начинаем список игр заново.
            self._history["stream_id"] = stream_id
            self._history["games"] = [game] if game else []
            changed = True
        elif game and game not in self._history.get("games", []):
            games = self._history.setdefault("games", [])
            games.append(game)
            if len(games) > MAX_GAMES:
                del games[0 : len(games) - MAX_GAMES]
            changed = True

        if game and game != self._history.get("game"):
            self._history["game"] = game
            changed = True
        if title and title != self._history.get("title"):
            self._history["title"] = title
            changed = True
        for key, value in (
            ("started_at", stream.get("createdAt")),
            ("thumbnail", stream.get("previewImageURL")),
        ):
            if value and self._history.get(key) != value:
                self._history[key] = value
                changed = True

        self._history["last_live_at"] = now
        self._was_live = True
        if changed:
            self._save()

    async def _async_update_data(self) -> dict[str, Any]:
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
        settings = user.get("broadcastSettings") or {}
        title = (settings.get("title") or "").strip() or None
        stream = user.get("stream")
        live = bool(stream and stream.get("type") == "live")

        if live:
            self._remember_live(stream, title)
            return {
                "live": True,
                "title": title or self._history.get("title"),
                "game": ((stream.get("game") or {}).get("name")) or None,
                "games": list(self._history.get("games", [])),
                "viewers": stream.get("viewersCount"),
                "started_at": stream.get("createdAt"),
                "thumbnail": stream.get("previewImageURL"),
                "stream_id": stream.get("id"),
                "last_live_at": self._history.get("last_live_at"),
                "display_name": user.get("displayName"),
            }

        if self._was_live:
            self._was_live = False
            self._save()

        return {
            "live": False,
            # Офлайн: название пустое, зрителей 0.
            "title": "",
            "game": self._history.get("game"),
            "games": list(self._history.get("games", [])),
            "viewers": 0,
            "started_at": self._history.get("started_at"),
            "thumbnail": self._history.get("thumbnail"),
            "stream_id": self._history.get("stream_id"),
            "last_live_at": self._history.get("last_live_at"),
            "display_name": user.get("displayName"),
        }
