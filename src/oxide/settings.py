import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo

from calagoapi.utils.exceptions import CalagoAPIError
from mapres import MapResError, loadConfig
from ruamel.yaml.error import YAMLError

from oxide.configclasses.config import GlobalConfig, ServerSettings
from oxide.configclasses.evaluation import EvaluationConfig, resolve_evaluation_profiles
from oxide.configclasses.logging import LoggingConfig
from oxide.configclasses.messages import MessagesConfig


class ConfigurationError(CalagoAPIError):
    '''The configuration must be edited before a server can be monitored; retrying cannot help.'''


class SettingsManager:
    '''Holds the settings, which are empty until `load` is called when Oxide starts.'''

    def __init__(self):
        self.config_dir = None
        self.config = None
        self.evaluation_profiles = {}
        self.evaluation = None
        self.logging = None
        self.messages = None
        self.servers = []

    def load(self):
        try:
            self._load()
        except (MapResError, YAMLError, ValueError, OSError) as error:
            raise ConfigurationError(f'The configuration in {self.config_dir} is invalid. {error}') from error

    def _load(self):
        self.config_dir = Path(os.environ.get('OXIDE_CONFIG_DIR', '/home/container/config'))
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.config = loadConfig(GlobalConfig, runtime_path=str(self.config_dir / 'config.yaml'))
        evaluation_config = loadConfig(EvaluationConfig, runtime_path=str(self.config_dir / 'profiles.yaml'))
        self.evaluation_profiles = resolve_evaluation_profiles(evaluation_config.profiles)
        self.evaluation = self.evaluation_profiles['default']
        self.logging = loadConfig(LoggingConfig, runtime_path=str(self.config_dir / 'logging.yaml'))
        self._validate_timezone(self.logging.timezone)
        self.messages = loadConfig(MessagesConfig, runtime_path=str(self.config_dir / 'messages.yaml'))
        self.servers = self._load_servers(self.config.servers)

    def _validate_timezone(self, name):
        try:
            ZoneInfo(name)
        # Unknown names raise a KeyError, and names of folders an OSError.
        except (KeyError, TypeError, ValueError, OSError):
            raise ValueError(
                f'timezone in logging.yaml must be a name such as America/Chicago, not {name!r}'
            ) from None

    def _load_servers(self, entries):
        if not isinstance(entries, list) or not entries:
            raise ValueError('Oxide config must contain a non-empty servers list')

        servers = []
        ids = set()
        for index, entry in enumerate(entries):
            label = f'servers[{index}]'
            if not isinstance(entry, dict):
                raise ValueError(f'{label} must be a mapping')

            oxide_id = entry.get('oxide-id')
            if not isinstance(oxide_id, str) or not re.fullmatch(r'[a-z0-9_-]{1,32}', oxide_id):
                raise ValueError(f'{label}.oxide-id must be lowercase, 1-32 characters')
            if oxide_id in ids:
                raise ValueError(f'{label}.oxide-id is duplicated: {oxide_id}')
            ids.add(oxide_id)

            display_name = entry.get('display-name', oxide_id)
            description = entry.get('description', display_name)
            evaluation_profile = entry.get('evaluation-profile', 'default')
            if not isinstance(evaluation_profile, str) or not evaluation_profile.strip():
                raise ValueError(f'{label}.evaluation-profile must be a non-empty profile ID')
            evaluation_profile = evaluation_profile.strip()
            if evaluation_profile not in self.evaluation_profiles:
                raise ValueError(f'{label}.evaluation-profile references unknown profile {evaluation_profile!r}')
            server_id = entry.get('server-id')
            minecraft = entry.get('minecraft')
            if not isinstance(minecraft, dict):
                raise ValueError(f'{label}.minecraft must be a mapping')

            server_ip = minecraft.get('server-ip')
            server_port = minecraft.get('server-port')
            hungerbridge = minecraft.get('hungerbridge')
            if not isinstance(hungerbridge, dict):
                raise ValueError(f'{label}.minecraft.hungerbridge must be a mapping')

            servers.append(ServerSettings(
                oxide_id=oxide_id,
                display_name=display_name,
                description=description,
                evaluation_profile=evaluation_profile,
                server_id=server_id,
                server_ip=server_ip,
                server_port=server_port,
                bridge_url=hungerbridge.get('url'),
                bridge_token_id=hungerbridge.get('token-id'),
                bridge_token_secret=hungerbridge.get('token-secret'),
            ))
        return servers


settings = SettingsManager()
