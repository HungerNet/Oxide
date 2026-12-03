import os
from pathlib import Path

from mapres import loadConfig

from oxidepy.configclasses.config import GlobalConfig
from oxidepy.configclasses.evaluation import EvaluatorConfig
from oxidepy.configclasses.logging import LoggingConfig
from oxidepy.configclasses.messages import MessagesConfig
from oxidepy.configclasses.watcher import WatcherConfig


class SettingsManager:
    def __init__(self):
        self.config_dir = Path(os.environ.get('OXIDE_CONFIG_DIR', '/home/container/config'))
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.config = loadConfig(GlobalConfig, runtime_path=str(self.config_dir / 'config.yaml'))
        self.evaluation = loadConfig(EvaluatorConfig, runtime_path=str(self.config_dir / 'evaluation.yaml'))
        self.logging = loadConfig(LoggingConfig, runtime_path=str(self.config_dir / 'logging.yaml'))
        self.messages = loadConfig(MessagesConfig, runtime_path=str(self.config_dir / 'messages.yaml'))
        self.watcher = loadConfig(WatcherConfig, runtime_path=str(self.config_dir / 'watcher.yaml'))

settings = SettingsManager()
