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

    def _sample_resources(self):
        # CalagoAPI serves getRAM() and getCPU() from a cache that only refresh() updates.
        try:
            self.server.refresh()
        except Exception:
            return None, None
        return self._get(self.server.getRAM, gb=True), self._get(self.server.getCPU)

    def snapshot(self, duration=0.0, interval=0.5, drop_outliers=0):
        ram_samples = []
        cpu_samples = []

        if duration > 0:
            end = time.time() + duration
            while time.time() < end:
                ram, cpu = self._sample_resources()
                ram_samples.append(ram)
                cpu_samples.append(cpu)
                time.sleep(interval)
        else:
            ram, cpu = self._sample_resources()
            ram_samples.append(ram)
            cpu_samples.append(cpu)

        def smooth(values):
            values = [value for value in values if value is not None]
            if not values:
                return None

            # A slow panel yields fewer samples; always keep at least one.
            drop = min(max(drop_outliers, 0), (len(values) - 1) // 2)
            values = sorted(values)[drop:len(values) - drop]

            return mean(values)

        ram = smooth(ram_samples)
        cpu = smooth(cpu_samples)

        uptime_seconds = self._get(self.server.bridge.getUptime)
        if uptime_seconds is not None:
            uptime_seconds = uptime_seconds / 1000

        player_stats = self._get(self.server.bridge.getPlayerStats)
        if player_stats:
            players = player_stats.get('count')
        else:
            players = None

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
