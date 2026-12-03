from mapres import datamap

@datamap.braces.config(recursive=True)
class GlobalConfig:
    __user_config_path__ = 'config/config.yaml'
    __default_config_path__ = 'defaultconfigs/config.yaml'

    brand_name: str = 'branding.name'

    server_name: str = 'server.name'
    server_domain: str = 'server.domain'
    server_port: int = 'server.port'

    panel_url: str = 'calagoapi.url'
    panel_api_key: str = 'calagoapi.api_key'
    server_id: str = 'calagoapi.server_id'

    bridge_url: str = 'hungerbridge.url'
    bridge_token_id: str = 'hungerbridge.token_id'
    bridge_token_secret: str = 'hungerbridge.token_secret'

    bot_webhook_enabled: bool = 'hungernetbot.enabled'
    bot_webhook_url: str = 'hungernetbot.url'
    bot_webhook_token: str = 'hungernetbot.token'
