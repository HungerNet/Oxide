from mapres import datamap

@datamap.braces.config(recursive=True)
class MessagesConfig:
    __user_config_path__ = 'config/messages.yaml'
    __default_config_path__ = 'defaultconfigs/messages.yaml'

    prefix: str = 'prefix'
    broadcast_restart_at: str = 'broadcast_restart_at'
    minute_template: str = 'broadcast_templates.minutes'
    second_template: str = 'broadcast_templates.seconds'

    startup: str = 'logging.startup'
    shutdown: str = 'logging.shutdown'
    sampling_failure: str = 'logging.sampling_failure'
    scheduled: str = 'logging.scheduled'
    scheduled_restart_cancelled: str = 'restarts.scheduled_restart_cancelled'
    immediate_restart: str = 'logging.immediate_restart'
    no_restart: str = 'logging.no_restart'

    reason_ram: str = 'reasons.ram'
    reason_cpu: str = 'reasons.cpu'
    reason_uptime: str = 'reasons.uptime'
    reason_players: str = 'reasons.players'
    reason_tps: str = 'reasons.tps'
    reason_tps_1m: str = 'reasons.tps_1m'
    reason_tps_5m: str = 'reasons.tps_5m'
    reason_tps_15m: str = 'reasons.tps_15m'
    reason_mspt: str = 'reasons.mspt'
    reason_loaded_chunks: str = 'reasons.loaded_chunks'
    reason_loaded_entities: str = 'reasons.loaded_entities'
    reason_gc_pause_ms: str = 'reasons.gc_pause_ms'
    reason_thread_peak: str = 'reasons.thread_peak'

    restart_action_sent: str = 'restarts.restart_action_sent'
    server_back_online: str = 'restarts.back_online'
    server_back_online_log: str = 'restarts.back_online_log'
    server_failed_restart: str = 'restarts.failed_restart'
