from mapres import datamap

@datamap.braces.config(recursive=True)
class LoggingConfig:
    __user_config_path__ = 'config/logging.yaml'
    __default_config_path__ = 'defaultconfigs/logging.yaml'

    logger_name: str = 'logger.name'
    log_path: str = 'logger.log_path'

    info_prefix: str = 'prefixes.info'
    warn_prefix: str = 'prefixes.warn'
    error_prefix: str = 'prefixes.error'
    debug_prefix: str = 'prefixes.debug'
    fatal_prefix: str = 'prefixes.fatal'

    enable_terminal_clearing: bool = 'terminal.enable_clearing'
    handle_keyboard_interrupt: bool = 'terminal.handle_keyboard_interrupt'

    timezone: str = 'timezone'