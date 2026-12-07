from mapres import MapResolver, maps


class Evaluator:
    def __init__(self, config, messages):
        self.config = config
        self.messages = messages
        self.resolver = MapResolver()
        self.resolver.layers.add_layer([messages, maps.math, maps.strings])

    def evaluate(self, metrics):
        score = 0
        reasons = []

        def check(name, value, threshold, weight, compare='>', *, count_weight=True):
            nonlocal score

            if value is None or weight <= 0:
                return False

            bad = value > threshold if compare == '>' else value < threshold
            if bad:
                if count_weight:
                    score += weight
                template = getattr(self.messages, f'reason_{name}')
                reasons.append(self.resolver.res(
                    template,
                    extra_maps={'value': value, 'threshold': threshold},
                ))
            return bad

        check('ram', metrics['ram_gib'], self.config.threshold_ram, self.config.weight_ram, '>')
        check('cpu', metrics['cpu_percent'], self.config.threshold_cpu, self.config.weight_cpu, '>')

        uptime_seconds = metrics['uptime_seconds']
        if uptime_seconds is not None:
            uptime_minutes = uptime_seconds / 60
            check('uptime', uptime_minutes, self.config.threshold_uptime, self.config.weight_uptime, '<')

        check('players', metrics['players'], self.config.threshold_players, self.config.weight_players, '>')

        tps_weight = 0
        for name, value, threshold, weight in (
            ('tps', metrics['tps'], self.config.threshold_tps, self.config.weight_tps),
            ('tps_1m', metrics['tps_1m'], self.config.threshold_tps_1m, self.config.weight_tps_1m),
            ('tps_5m', metrics['tps_5m'], self.config.threshold_tps_5m, self.config.weight_tps_5m),
            ('tps_15m', metrics['tps_15m'], self.config.threshold_tps_15m, self.config.weight_tps_15m),
        ):
            if check(name, value, threshold, weight, '<', count_weight=False):
                tps_weight = max(tps_weight, weight)
        score += tps_weight

        check('mspt', metrics['mspt'], self.config.threshold_mspt, self.config.weight_mspt, '>')

        chunks = metrics['loaded_chunks']
        if chunks:
            check('loaded_chunks', chunks.get('total'), self.config.threshold_loaded_chunks,
                  self.config.weight_loaded_chunks, '>')

        entities = metrics['loaded_entities']
        if entities:
            check('loaded_entities', entities.get('total'), self.config.threshold_loaded_entities,
                  self.config.weight_loaded_entities, '>')

        gc_stats = metrics['gc_stats']
        if gc_stats:
            check('gc_pause_ms', gc_stats.get('last_gc_pause_ms'),
                  self.config.threshold_gc_pause_ms, self.config.weight_gc_pause_ms, '>')

        thread_stats = metrics['thread_stats']
        if thread_stats:
            check('thread_peak', thread_stats.get('peak'),
                  self.config.threshold_thread_peak, self.config.weight_thread_peak, '>')

        return {
            'score': score,
            'flags': [reason.split(':', 1)[0] for reason in reasons],
            'reasons': reasons,
        }
