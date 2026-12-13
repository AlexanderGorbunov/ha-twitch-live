"""Twitch Live: сенсор с названием трансляции."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_LOGIN, DOMAIN
from .coordinator import TwitchLiveCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Создать сенсор трансляции для стримера."""
    coordinator: TwitchLiveCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([TwitchStreamSensor(coordinator, entry)])


class TwitchStreamSensor(CoordinatorEntity[TwitchLiveCoordinator], SensorEntity):
    """Состояние — название трансляции, атрибуты — игры, зрители и т.д."""

    _attr_has_entity_name = True
    _attr_name = "Stream"
    _attr_icon = "mdi:television-classic"

    def __init__(
        self,
        coordinator: TwitchLiveCoordinator,
        entry: ConfigEntry,
    ) -> None:
        super().__init__(coordinator)
        self._login: str = entry.data[CONF_LOGIN]
        self._attr_unique_id = f"{DOMAIN}_{self._login}_stream"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self._login)},
            name=coordinator.display_name,
            manufacturer="Twitch",
            model="Стример",
            configuration_url=f"https://www.twitch.tv/{self._login}",
        )

    @property
    def native_value(self) -> str | None:
        """Название трансляции (последнее известное, если офлайн)."""
        return (self.coordinator.data or {}).get("title")

    @property
    def extra_state_attributes(self) -> dict:
        """Игры за стрим, зрители и прочие детали."""
        data = self.coordinator.data or {}
        return {
            "live": data.get("live"),
            "game": data.get("game"),
            "games": data.get("games", []),
            "viewers": data.get("viewers"),
            "started_at": data.get("started_at"),
            "thumbnail": data.get("thumbnail"),
            "last_live_at": data.get("last_live_at"),
            "stream_id": data.get("stream_id"),
            "login": self._login,
            "url": f"https://www.twitch.tv/{self._login}",
        }
