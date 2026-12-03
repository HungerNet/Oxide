import os
from pathlib import Path

from mapres import loadConfig

from serverwatcher.configclasses.config import GlobalConfig
from serverwatcher.configclasses.evaluation import EvaluatorConfig
from serverwatcher.configclasses.logging import LoggingConfig
from serverwatcher.configclasses.messages import MessagesConfig
from serverwatcher.configclasses.watcher import WatcherConfig


class SettingsManager:
    def __init__(self):
        self.config_dir = Path(os.environ.get('SERVERWATCHER_CONFIG_DIR', '/home/container/config'))
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.config = loadConfig(GlobalConfig, runtime_path=str(self.config_dir / 'config.yaml'))
        self.evaluation = loadConfig(EvaluatorConfig, runtime_path=str(self.config_dir / 'evaluation.yaml'))
        self.logging = loadConfig(LoggingConfig, runtime_path=str(self.config_dir / 'logging.yaml'))
        self.messages = loadConfig(MessagesConfig, runtime_path=str(self.config_dir / 'messages.yaml'))
        self.watcher = loadConfig(WatcherConfig, runtime_path=str(self.config_dir / 'watcher.yaml'))

settings = SettingsManager()
