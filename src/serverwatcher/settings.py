from pathlib import Path

from mapres import loadConfig

from serverwatcher.configclasses.config import GlobalConfig
from serverwatcher.configclasses.evaluation import EvaluatorConfig
from serverwatcher.configclasses.logging import LoggingConfig
from serverwatcher.configclasses.messages import MessagesConfig
from serverwatcher.configclasses.watcher import WatcherConfig


class SettingsManager:
    def __init__(self):
        Path('config').mkdir(parents=True, exist_ok=True)
        self.config = loadConfig(GlobalConfig, write_default=False)
        self.evaluation = loadConfig(EvaluatorConfig, write_default=False)
        self.logging = loadConfig(LoggingConfig, write_default=False)
        self.messages = loadConfig(MessagesConfig, write_default=False)
        self.watcher = loadConfig(WatcherConfig, write_default=False)

settings = SettingsManager()
