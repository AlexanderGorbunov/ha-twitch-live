"""Twitch Live: бинарный сенсор «стримит / не стримит»."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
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
    """Создать сенсор для стримера."""
    coordinator: TwitchLiveCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([TwitchLiveBinarySensor(coordinator, entry)])


class TwitchLiveBinarySensor(
    CoordinatorEntity[TwitchLiveCoordinator], BinarySensorEntity
):
    """on = стрим идёт, off = офлайн."""

    _attr_has_entity_name = True
    _attr_name = "Live"
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_icon = "mdi:twitch"

    def __init__(
        self,
        coordinator: TwitchLiveCoordinator,
        entry: ConfigEntry,
    ) -> None:
        super().__init__(coordinator)
        self._login: str = entry.data[CONF_LOGIN]
        self._attr_unique_id = f"{DOMAIN}_{self._login}_live"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self._login)},
            name=coordinator.display_name,
            manufacturer="Twitch",
            model="Стример",
            configuration_url=f"https://www.twitch.tv/{self._login}",
        )

    @property
    def is_on(self) -> bool:
        """Стрим идёт?"""
        return bool((self.coordinator.data or {}).get("live"))

    @property
    def extra_state_attributes(self) -> dict:
        """Детали стрима; title и game остаются и в офлайне."""
        data = self.coordinator.data or {}
        attrs: dict = {
            "login": self._login,
            "url": f"https://www.twitch.tv/{self._login}",
            "title": data.get("title"),
            "game": data.get("game"),
            "last_live_at": data.get("last_live_at"),
        }
        if data.get("live"):
            attrs.update(
                {
                    "viewers": data.get("viewers"),
                    "started_at": data.get("started_at"),
                    "thumbnail": data.get("thumbnail"),
                    "stream_id": data.get("stream_id"),
                }
            )
        return attrs
