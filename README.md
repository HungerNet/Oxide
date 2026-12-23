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
- Subsequent starts update the checkout and its Python libraries when `AUTO_UPDATE` is enabled, sync the Python environment, and run Oxide.

The egg defaults to the `main` branch and enables startup auto-updates. Set `AUTO_UPDATE` to `0` to keep the installed checkout and library versions fixed, or change `GIT_BRANCH` to use another branch.

`HUNGERLIB_DEV`, `MAPRES_DEV`, and `C2E_DEV` each upgrade their package to the latest prerelease with `uv` on every startup; C2E is optional and is not required by Oxide itself. Choose the Oxide source branch with `GIT_BRANCH`.

## Logging

Oxide clears the terminal once during startup and keeps concurrent server output readable through server labels. The default prefixes include both the display name and stable Oxide ID, for example `[INFO] [SMP/smp]`. Prefix templates are configurable in `logging.yaml` and can reference `{{display_name}}` and `{{oxide_id}}`. Terminal file logs share `Oxide_<date>.log`, with the server label included before the message.

The YAML files in `src/oxide/defaultconfigs/` are the packaged defaults. MapRes copies each one into `/home/container/config/` on first startup and fills missing keys with defaults without replacing overrides. The runtime files are not committed as duplicate defaults: `config.yaml` contains server/API/webhook settings, `logging.yaml` contains logging and terminal settings, and `profiles.yaml` contains named monitoring and restart profiles. `OXIDE_CONFIG_DIR` can override this path for non-container installs.

## HungerNet Bot Webhook
Set `hungernetbot.enabled` to `True`, `hungernetbot.url` to the Bot's `/webhook` endpoint, and `hungernetbot.token` to the same secret configured as `webhook-secrets.hungercore` in HungerNet Bot's `data/config.yaml`. For example:

```yaml
hungernetbot:
  enabled: True
  url: 'https://bot.example.com/webhook'
  token: 'replace-with-the-shared-webhook-token'
```

The webhook reports restart scheduling and outcomes, sampling failures, and startup validation or unexpected errors. Leave it disabled if no HungerNet Bot receiver is configured.

Oxide supports multiple Minecraft servers, and each one is monitored independently. If a server or the panel is unreachable at startup, or monitoring fails, Oxide retries that server after 30 seconds, doubling up to 5 minutes, while the others carry on. The webhook reports each failure once, not on every retry or evaluation. A server with incomplete configuration is skipped until you fix `config.yaml` and restart; Oxide exits only when no server is configured correctly, or when a configuration file is invalid, and says what to fix.

Configure one entry per server:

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

Add profiles to `profiles.yaml` and select one with `evaluation-profile` in `config.yaml`. Omit `evaluation-profile` to use `default`. A profile may use `extends` to inherit another complete profile and override only selected sections:

```yaml
profiles:
  - id: default

  - id: conservative
    extends: default
    restart:
      wait: 60
    schedule:
      low_score_delay: 180
```

Each profile is grouped into `monitoring`, `sampling`, `metric_thresholds`, `score_weights`, `restart`, and `schedule`. Derived profiles inherit every omitted value; unknown IDs, unknown keys, and inheritance cycles stop Oxide startup. The default profile documents each option and its units. Existing `evaluation.yaml` files are not migrated automatically: move the file to `profiles.yaml` and rename its keys to match the new sections.

### Restart Decisions

Each breached metric adds its configured weight to the health score. Metrics with a weight of `0` are disabled and do not produce evaluation flags. Metrics that HungerBridge reports as unavailable (`-1`) are ignored. Chunk and entity counts are off by default because they grow with the number of players; choose thresholds that fit your server before giving them a weight. The TPS windows are reported individually, but together contribute only the highest weight among the breached windows so overlapping time ranges do not multiply the score. `metric_thresholds.uptime_hours` adds its weight once the server has been online for at least that many hours. `restart.min_server_uptime` remains a separate guard against restarting soon after a boot.

Restart actions require consecutive unhealthy evaluations. Configure `restart.unhealthy_evaluations` to change the number required; it defaults to `2`. Missing required samples break the streak. When a restart is scheduled, Oxide continues checking every `monitoring.check_interval`; `restart.recovery_evaluations` controls how many consecutive healthy evaluations cancel it and defaults to `2`. The last check starts 30 seconds before the restart. Both settings must be positive integers.

After confirmation, no players online allows an immediate restart. With players online, Oxide uses the greater of the score delay and player-count delay. `score_delay_cutoff` selects the low or high score delay. `low_players_max` and `mid_players_max` set inclusive player-count bounds; higher counts use the high-player delay. All delay values are minutes.

Player tiers default to 1–5, 6–15, and 16+ players with delays of 30, 60, and 120 minutes. Player count affects scheduling only, not the health score. `restart_marks` sets clock-minute choices; `countdown_minutes` sets remaining-time announcements. Restart times use the `timezone` in `logging.yaml`; `{{zone}}` in `messages.yaml` shows its current abbreviation, such as `CST` or `CDT`. `sampling.outlier_drop` is removed from both ends of each sample window.

## Callable Maps in Messages

Oxide registers MapRes's string and math maps for message and logging templates. String operations include `upper`, `lower`, `title`, `capitalize`, and `trim`; math operations include `round`, `abs`, `floor`, `ceil`, `min`, and `max`.

Arguments can be map keys/paths, numeric literals, or quoted string literals. Callable templates use `$(...)`; for example, `$(strings.upper(oxide_id))`, `$(math.round(threshold_ram, 2))`, and `$(round(4.25629, 2))`. Numeric map values and numeric strings can be used by math operations. `round` uses decimal half-up behavior. Nested calls are not supported.
