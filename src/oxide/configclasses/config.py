from dataclasses import dataclass

from mapres import datamap


@datamap.braces.config(recursive=True)
class GlobalConfig:
    __user_config_path__ = 'config/config.yaml'
    __default_config_path__ = 'defaultconfigs/config.yaml'

    brand_name: str = 'branding.name'
    panel_url: str = 'panel.url'
    panel_api_key: str = 'panel.api_key'
    bot_webhook_enabled: bool = 'hungernetbot.enabled'
    bot_webhook_url: str = 'hungernetbot.url'
    bot_webhook_token: str = 'hungernetbot.token'
    servers: list = 'servers'


@dataclass
class ServerSettings:
    oxide_id: str = ''
    display_name: str = ''
    description: str = ''
    evaluation_profile: str = 'default'
    server_id: str = ''
    server_ip: str = ''
    server_port: int = 25565
    bridge_url: str = ''
    bridge_token_id: str = ''
    bridge_token_secret: str = ''


class fallbacks:
    brand_name = 'Oxide'
    panel_url = 'https://panel.example.com'
    panel_api_key = 'CHANGE_ME'
    bot_webhook_enabled = False
    bot_webhook_url = 'https://bot.example.com/webhook'
    bot_webhook_token = 'CHANGE_ME'
    servers = []
