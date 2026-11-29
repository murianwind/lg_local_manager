"""The persistent notifications this integration shows."""

from __future__ import annotations

from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant

from .const import DOMAIN


def async_notify_reconnect(hass: HomeAssistant, mac: str, name: str, *, registered: bool) -> None:
    """Tell the user an appliance has to reconnect to Wi-Fi to pick up the change."""
    korean = hass.config.language.startswith("ko")
    if registered:
        title = "LG 가전 로컬 제어 켜짐" if korean else "LG appliance: local control on"
        message = (
            f"{name}을(를) 등록했습니다. 새 DNS 경로를 쓰려면 이 가전의 Wi-Fi 연결을 "
            "끊었다가 다시 연결하세요(공유기 화면에서 연결 끊기, 또는 전원 껐다 켜기)."
            if korean
            else f"{name} is registered. Disconnect it from Wi-Fi and let it reconnect (from the "
            "router's page, or power-cycle it) so it uses the new DNS path."
        )
    else:
        title = "LG 가전 로컬 제어 꺼짐" if korean else "LG appliance: local control off"
        message = (
            f"{name}을(를) 해제했습니다. 원래 경로로 돌아가려면 이 가전의 Wi-Fi 연결을 "
            "끊었다가 다시 연결하세요."
            if korean
            else f"{name} is unregistered. Disconnect it from Wi-Fi and let it reconnect to go "
            "back to the original path."
        )
    persistent_notification.async_create(
        hass, message, title=title, notification_id=f"{DOMAIN}_reconnect_{mac}"
    )
