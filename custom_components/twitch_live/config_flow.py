"""Config flow для Twitch Live."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

import voluptuous as vol

from aiohttp import ClientError

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_CLIENT_ID,
    CONF_LOGIN,
    CONF_SCAN_INTERVAL,
    CONF_URL,
    DEFAULT_CLIENT_ID,
    DEFAULT_SCAN_INTERVAL,
    GQL_URL,
    LOGIN_RE,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    USER_AGENT,
    USER_QUERY,
)

_LOGGER = logging.getLogger(__name__)


def parse_login(value: str) -> str | None:
    """Вытащить логин из ссылки twitch.tv/<login> или из самого логина."""
    text = (value or "").strip()
    text = re.sub(r"^https?://", "", text, flags=re.IGNORECASE)
    text = text.split("?")[0].split("#")[0].strip("/")
    if text.lower().startswith("www."):
        text = text[4:]
    parts = [p for p in text.split("/") if p]
    if parts and parts[0].lower() in ("twitch.tv", "m.twitch.tv", "player.twitch.tv"):
        parts = parts[1:]
    login = parts[0] if parts else ""
    if re.fullmatch(LOGIN_RE, login):
        return login.lower()
    return None


async def async_lookup_user(hass, login: str, client_id: str) -> dict | None:
    """Проверить, что канал существует."""
    session = async_get_clientsession(hass)
    payload = {"query": USER_QUERY, "variables": {"login": login}}
    headers = {
        "Client-ID": client_id,
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }
    async with asyncio.timeout(15):
        response = await session.post(GQL_URL, json=payload, headers=headers)
        data = await response.json(content_type=None)
    if response.status != 200:
        raise RuntimeError(f"HTTP {response.status}")
    if errors := data.get("errors"):
        message = errors[0].get("message") if isinstance(errors, list) else errors
        raise RuntimeError(str(message))
    return (data.get("data") or {}).get("user")


class TwitchLiveConfigFlow(ConfigFlow, domain="twitch_live"):
    """Добавление стримера по ссылке."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            login = parse_login(user_input[CONF_URL])
            client_id = (user_input.get(CONF_CLIENT_ID) or DEFAULT_CLIENT_ID).strip()

            if login is None:
                errors["base"] = "invalid_url"
            else:
                try:
                    user = await async_lookup_user(self.hass, login, client_id)
                except (TimeoutError, ClientError):
                    errors["base"] = "cannot_connect"
                except RuntimeError as err:
                    _LOGGER.warning("Twitch lookup failed: %s", err)
                    errors["base"] = "cannot_connect"
                else:
                    if user is None:
                        errors["base"] = "not_found"
                    else:
                        await self.async_set_unique_id(login)
                        self._abort_if_unique_id_configured()
                        return self.async_create_entry(
                            title=user.get("displayName") or login,
                            data={
                                CONF_LOGIN: login,
                                CONF_CLIENT_ID: client_id,
                            },
                        )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_URL): str,
                    vol.Optional(
                        CONF_CLIENT_ID, default=DEFAULT_CLIENT_ID
                    ): str,
                }
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return TwitchLiveOptionsFlow()


class TwitchLiveOptionsFlow(OptionsFlow):
    """Интервал опроса и Client-ID."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_SCAN_INTERVAL,
                        default=self.config_entry.options.get(
                            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                        ),
                    ): vol.All(
                        vol.Coerce(int),
                        vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
                    ),
                    vol.Optional(
                        CONF_CLIENT_ID,
                        default=self.config_entry.data.get(
                            CONF_CLIENT_ID, DEFAULT_CLIENT_ID
                        ),
                    ): str,
                }
            ),
        )
