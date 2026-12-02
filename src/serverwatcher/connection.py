from calagoapi import Panel
from calagoapi.extensions import enable
from calagoapi.utils.exceptions import CalagoAPIError

from .settings import settings


enable('minecraft')


def setupServer():
    panel = Panel(
        url=settings.config.panel_url,
        api_key=settings.config.panel_api_key,
        name='ServerWatcher',
    )

    if not panel.ping():
        raise CalagoAPIError(f"Panel unreachable: {settings.config.panel_url}")

    if not panel.validateAPI():
        raise CalagoAPIError('Invalid panel API key')

    address = f"{settings.config.server_domain}:{settings.config.server_port}"
    server = panel.minecraft.getServer(
        server_id=settings.config.server_id,
        name=settings.config.server_name,
        address=address,
        bridge_url=settings.config.bridge_url,
        bridge_token_id=settings.config.bridge_token_id,
        bridge_token_secret=settings.config.bridge_token_secret,
    )

    if not server.isBridgeReachable():
        raise CalagoAPIError('HungerBridge is unreachable or its credentials are invalid')

    return panel, server
