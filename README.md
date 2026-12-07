# Oxide
A highly configurable Minecraft server monitoring and restart engine for HungerBridge / Calagopus-based Minecraft servers.

## System requirements
|             | **Minimum** | **Recommended** |
| ----------- | ----------- | --------------- | 
|  **RAM**    |   128 MB    |      256 MB     |
| **Storage** |   256 MB    |      1 GB       |

## Prerequisites
**Calagopus Panel / API credentials**
- You must have the server on a Calagopus Panel
- You need a valid client API token
**HungerBridge**
- Install [HungerBridge from Modrinth](https://modrinth.com/project/hungerbridge) on the Minecraft server you wish to monitor
- HungerBridge supports `Fabric`, `Quilt`, `Paper`, `Purpur`, and `Folia`
**A dedicated Python environment**
- Oxide requires a Python 3.14+ environment to run
*HungerNet Bot*
- Optional. Configure its webhook endpoint and shared token in `config/config.yaml`.
*Logging directory*
- Optional. Only necessary if you want to use file logging.

## Installation
- Import the [Oxide Calagopus egg](https://github.com/HungerNet/Oxide/blob/main/eggs/egg-oxide.json) into your panel and create a server with Python 3.14.
- Run the installer. It checks out the configured Git branch and installs `uv`; Python dependencies are synced on startup.
- Start the server once to generate the runtime YAML files in `/home/container/config/`. Set the required panel/server credentials in `/home/container/config/config.yaml`, then restart.
- Missing runtime files are copied from packaged defaults without overwriting existing files. The example panel and API credentials are placeholders, so valid credentials are required before the watcher can connect.
- Subsequent starts update the checkout when `AUTO_UPDATE` is enabled, sync the Python environment, and run Oxide.

The egg defaults to the `main` branch and enables startup auto-updates. Set `AUTO_UPDATE` to `0` to keep the installed checkout fixed, or change `GIT_BRANCH` to use another branch.

`HUNGERLIB_DEV`, `MAPRES_DEV`, and `C2E_DEV` each upgrade their package to the latest prerelease with `uv` on every startup; C2E is optional and is not required by Oxide itself. Choose the Oxide source branch with `GIT_BRANCH`.

## Logging

Oxide clears the terminal once during startup and keeps concurrent server output readable through server labels. The default prefixes include both the display name and stable Oxide ID, for example `[INFO] [SMP/smp]`. Prefix templates are configurable in `logging.yaml` and can reference `{{display_name}}` and `{{oxide_id}}`. Terminal file logs share `Oxide_<date>.log`, with the server label included before the message.

The YAML files in `src/oxide/defaultconfigs/` are the packaged defaults. MapRes copies each one into `/home/container/config/` on first startup and fills missing keys with defaults without replacing overrides. The runtime files are not committed as duplicate defaults: `config.yaml` contains server/API/webhook settings, `logging.yaml` contains logging and terminal settings, and `evaluation.yaml` contains named evaluation, scheduling, and restart profiles. `OXIDE_CONFIG_DIR` can override this path for non-container installs.

## HungerNet Bot Webhook
Set `hungernetbot.enabled` to `True`, `hungernetbot.url` to the Bot's `/webhook` endpoint, and `hungernetbot.token` to the same secret configured as `BRIDGE_WEBHOOK_TOKEN` in HungerNet Bot. For example:

```yaml
hungernetbot:
  enabled: True
  url: 'https://bot.example.com/webhook'
  token: 'replace-with-the-shared-webhook-token'
```

The webhook reports restart scheduling and outcomes, sampling failures, and startup validation or unexpected errors. Leave it disabled if no HungerNet Bot receiver is configured.

Oxide supports multiple Minecraft servers. Configure one entry per server:

```yaml
panel:
  url: 'https://panel.example.com'
  api_key: 'CHANGE_ME'

hungernetbot:
  enabled: True
  url: 'https://bot.example.com/webhook'
  token: 'replace-with-the-shared-webhook-token'

servers:
  - oxide-id: smp
    evaluation-profile: default
    display-name: SMP
    description: My SMP
    server-id: CHANGE_ME
    minecraft:
      server-ip: mc.smp.com
      server-port: 25565
      hungerbridge:
        url: https://api.smp.com
        token-id: CHANGE_ME
        token-secret: CHANGE_ME
```

Every webhook payload includes `oxide_id`, the Oxide server ID from the matching entry. HNB matches this to the `oxide-id` field in its server list and translates it to the Discord-facing `bot-id`. Unknown IDs are ignored by HNB.

## Evaluation Profiles

Add profiles to `evaluation.yaml` and select one with `evaluation-profile` in `config.yaml`. Omit `evaluation-profile` to use `default`. A profile may use `extends` to inherit another complete profile and override only selected sections:

```yaml
profiles:
  - id: default
    # Complete sampling, thresholds, weights, restart, schedule, and watch_interval values

  - id: conservative
    extends: default
    restart:
      wait_seconds: 60
    schedule:
      low_gap_minutes: 180
```

Unknown profile IDs and inheritance cycles stop Oxide startup. Derived profiles must resolve to complete effective values after inheritance.

### Restart Decisions

Each breached metric adds its configured weight to the evaluation score. Metrics with a weight of `0` are disabled and do not produce evaluation flags. The TPS windows are reported individually, but together contribute only the highest weight among the breached windows so overlapping time ranges do not multiply the score.

Restart actions require consecutive unhealthy evaluations. Configure `restart.unhealthy_evaluations` to change the number required; it defaults to `2`. Missing required samples break the streak. When a restart is scheduled, Oxide continues checking every `watch_interval`; `restart.recovery_evaluations` controls how many consecutive healthy evaluations cancel it and defaults to `2`. Both settings must be positive integers, and older profiles that omit them use these defaults.

After confirmation, the existing action policy applies: insufficient uptime suppresses a restart, and no players online allows an immediate restart. With players online, Oxide uses the greater of the health-score delay (`low_gap_minutes` or `high_gap_minutes`) and a configurable player tier: `player_neutral_limit` / `player_low_delay_minutes`, `player_medium_limit` / `player_medium_delay_minutes`, and `player_high_delay_minutes`.

Player tiers default to 1–5, 6–15, and 16+ players with delays of 30, 60, and 120 minutes. They are scheduling protection only: player count does not add or subtract health score points. Configure `player_neutral_limit`, `player_medium_limit`, `player_low_delay_minutes`, `player_medium_delay_minutes`, and `player_high_delay_minutes` in the `schedule` section.

## Callable Maps in Messages

Oxide registers MapRes's string and math maps for message and logging templates. String operations include `upper`, `lower`, `title`, `capitalize`, and `trim`; math operations include `round`, `abs`, `floor`, `ceil`, `min`, and `max`.

Arguments can be map keys/paths, numeric literals, or quoted string literals. For example, `{{strings.upper(oxide_id)}}`, `{{math.round(tps, 2)}}`, and `{{round(4.25629, 2)}}`. Numeric map values and numeric strings can be used by math operations. `round` uses decimal half-up behavior. Nested calls are not supported.
