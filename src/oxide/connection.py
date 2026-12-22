from calagoapi import Panel
from calagoapi.extensions import enable
from calagoapi.utils.exceptions import CalagoAPIError

from .settings import settings


enable('minecraft')


class ConfigurationError(CalagoAPIError):
    '''The configuration must be edited before this server can be monitored; retrying cannot help.'''


def validateConfiguration(server):
    required = {
        'panel.url': settings.config.panel_url,
        'panel.api_key': settings.config.panel_api_key,
        f'servers[{server.oxide_id}].server-id': server.server_id,
        f'servers[{server.oxide_id}].minecraft.server-ip': server.server_ip,
        f'servers[{server.oxide_id}].minecraft.server-port': server.server_port,
        f'servers[{server.oxide_id}].minecraft.hungerbridge.url': server.bridge_url,
        f'servers[{server.oxide_id}].minecraft.hungerbridge.token-id': server.bridge_token_id,
        f'servers[{server.oxide_id}].minecraft.hungerbridge.token-secret': server.bridge_token_secret,
    }
    unset = []
    for key, value in required.items():
        normalized = str(value).strip().lower() if value is not None else ''
        if not normalized or normalized == 'change_me' or 'example.com' in normalized:
            unset.append(key)

    if unset:
        keys = ', '.join(unset)
        config_path = settings.config_dir / 'config.yaml'
        raise ConfigurationError(
            f'Configuration is incomplete. Set {keys} in {config_path} before starting Oxide.'
        )


def setupServer(server):
    validateConfiguration(server)
    panel = Panel(
        url=settings.config.panel_url,
        api_key=settings.config.panel_api_key,
        name='Oxide',
    )

    try:
        if not panel.ping():
            raise CalagoAPIError(f"Panel unreachable: {settings.config.panel_url}")

        if not panel.validateAPI():
            raise CalagoAPIError('Invalid panel API key')

        address = f"{server.server_ip}:{server.server_port}"
        minecraft_server = panel.minecraft.getServer(
            server_id=server.server_id,
            name=server.display_name,
            address=address,
            bridge_url=server.bridge_url,
            bridge_token_id=server.bridge_token_id,
            bridge_token_secret=server.bridge_token_secret,
        )

        if not minecraft_server.isBridgeReachable():
            raise CalagoAPIError('HungerBridge is unreachable or its credentials are invalid')

        return panel, minecraft_server
    except Exception:
        panel.close()
        raise
