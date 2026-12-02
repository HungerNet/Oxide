import time
from statistics import mean


class MetricFetcher:
    def __init__(self, server):
        self.server = server

    def _get(self, method, *args, **kwargs):
        try:
            return method(*args, **kwargs)
        except Exception:
            return None

    def snapshot(self, duration=0.0, interval=0.5, drop_outliers=0):
        ram_samples = []
        cpu_samples = []

        if duration > 0:
            end = time.time() + duration
            while time.time() < end:
                ram_samples.append(self._get(self.server.getRAM, rounding=0, gb=True))
                cpu_samples.append(self._get(self.server.getCPU, rounding=0))
                time.sleep(interval)
        else:
            ram_samples.append(self._get(self.server.getRAM, rounding=0, gb=True))
            cpu_samples.append(self._get(self.server.getCPU, rounding=0))

        def smooth(values):
            values = [value for value in values if value is not None]
            if not values:
                return None

            values = sorted(values)
            if drop_outliers > 0:
                values = values[drop_outliers:len(values) - drop_outliers]

            return mean(values) if values else None

        ram = smooth(ram_samples)
        cpu = smooth(cpu_samples)

        uptime_seconds = self._get(self.server.bridge.getUptime)
        if uptime_seconds is not None:
            uptime_seconds = uptime_seconds / 1000

        player_stats = self._get(self.server.bridge.getPlayerStats)
        if player_stats:
            players = player_stats.get('count')
            max_players = player_stats.get('max')
        else:
            players = None
            max_players = None

        tps_stats = self._get(self.server.bridge.getTPSStats)
        if tps_stats:
            tps = tps_stats.get('current')
            tps_1m = tps_stats.get('1m')
            tps_5m = tps_stats.get('5m')
            tps_15m = tps_stats.get('15m')
        else:
            tps = None
            tps_1m = None
            tps_5m = None
            tps_15m = None

        loaded_chunks = self._get(self.server.bridge.getLoadedChunks)
        loaded_entities = self._get(self.server.bridge.getLoadedEntities)
        gc_stats = self._get(self.server.bridge.getGCStats)
        thread_stats = self._get(self.server.bridge.getThreadStats)

        return {
            'ram_gib': ram,
            'cpu_percent': cpu,
            'uptime_seconds': uptime_seconds,

            'players': players,
            'max_players': max_players,

            'tps': tps,
            'tps_1m': tps_1m,
            'tps_5m': tps_5m,
            'tps_15m': tps_15m,
            'mspt': self._get(self.server.bridge.getMSPT),

            'loaded_chunks': loaded_chunks,
            'loaded_entities': loaded_entities,

            'gc_stats': gc_stats,
            'thread_stats': thread_stats,
        }
