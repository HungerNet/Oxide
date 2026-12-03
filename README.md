# ServerWatcher
A highly configurable Minecraft server monitoring and restart engine for HungerBridge / Pterodactyl-based Minecraft servers.

## System requirements
|             | **Minimum** | **Recommended** |
| ----------- | ----------- | --------------- | 
|  **RAM**    |   128 MB    |      256 MB     |
| **Storage** |   256 MB    |      1 GB       |

## Prerequisites
**Pterodactyl Panel / API credentials**
- You must have the server on a Pterodactyl Panel
- You need a valid client API token
**HungerBridge**
- Install [HungerBridge from Modrinth](https://modrinth.com/project/hungerbridge) on the Minecraft server you wish to monitor
- HungerBridge supports `Fabric`, `Quilt`, `Paper`, `Purpur`, and `Folia`
**A dedicated Python environment**
- ServerWatcher requires a Python 3.14+ environment to run
*HungerNet Bot*
- Optional. Configure its webhook endpoint and shared token in `config/config.yaml`.
*Logging directory*
- Optional. Only necessary if you want to use file logging.

## Installation
- Import the [ServerWatcher Pterodactyl egg](https://github.com/HungerNet/ServerWatcher/blob/main/eggs/egg-serverwatcher.json) into your panel and create a server with Python 3.14.
- Run the installer. It checks out the configured Git branch and installs `uv`; Python dependencies are synced on startup.
- Start the server once to create the empty `config/` directory. Add the required panel/server credentials as local overrides in `config/config.yaml`, then restart.
- On startup, missing override files silently use their packaged defaults. The example panel and API credentials are placeholders, so valid credentials are required before the watcher can connect.
- Subsequent starts update the checkout when `AUTO_UPDATE` is enabled, sync the Python environment, and run ServerWatcher.

The egg defaults to the `main` branch and enables startup auto-updates. Set `AUTO_UPDATE` to `0` to keep the installed checkout fixed, or change `GIT_BRANCH` to use another branch.

Defaults are loaded directly from the packaged YAML files in `src/serverwatcher/defaultconfigs/`; ServerWatcher does not copy them into the project directory. To override settings, create a matching YAML file under `config/` with only the values you want to change. MapRes merges those overrides over packaged defaults. `config/config.yaml` overrides server/API and logging settings; `evaluation.yaml`, `messages.yaml`, and `watcher.yaml` override their corresponding settings.

## HungerNet Bot Webhook
Set `hungernetbot.enabled` to `True`, `hungernetbot.url` to the Bot's `/webhook` endpoint, and `hungernetbot.token` to the same secret configured as `BRIDGE_WEBHOOK_TOKEN` in HungerNet Bot. For example:

```yaml
hungernetbot:
  enabled: True
  url: 'https://bot.example.com/webhook'
  token: 'replace-with-the-shared-webhook-token'
```

The webhook reports restart scheduling and outcomes, sampling failures, and startup validation or unexpected errors. Leave it disabled if no HungerNet Bot receiver is configured.
