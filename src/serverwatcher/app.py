import time

from .connection import setupServer
from .evaluator import Evaluator
from .metricfetcher import MetricFetcher
from .actionperformer import ActionPerformer
from .router import Router
from .settings import settings


class ServerWatcher:
    def __init__(self):
        self.panel = None
        self.server = None
        self.router = None
        self.fetcher = None
        self.evaluator = Evaluator(settings.evaluation)
        self.action = None

    def startup(self):
        self.panel, self.server = setupServer()
        self.router = Router(self.server)
        self.fetcher = MetricFetcher(self.server)
        self.action = ActionPerformer(self.server, self.router, settings.watcher)

        self.router.info(settings.messages.startup)

    def decideAction(self, result, metrics):
        score = result['score']
        uptime = metrics['uptime_seconds']
        players = metrics['players']

        if score == 0:
            return 'none', None

        if uptime is not None:
            uptime_minutes = uptime / 60
            if uptime_minutes < settings.evaluation.threshold_min_uptime:
                return 'none', None

        if players == 0:
            return 'restart_now', None

        gap = score
        if gap <= settings.watcher.threshold_low_gap:
            return 'schedule_restart', settings.watcher.low_gap_minutes
        return 'schedule_restart', settings.watcher.high_gap_minutes

    def run(self):
        self.startup()

        try:
            while True:
                metrics = self.fetcher.snapshot(
                    duration=settings.evaluation.sample_duration,
                    interval=settings.evaluation.sample_interval,
                    drop_outliers=settings.evaluation.sample_outlier_drop,
                )

                missing = [name for name in ('ram_gib', 'cpu_percent', 'uptime_seconds', 'tps', 'players')
                           if metrics[name] is None]
                if missing:
                    self.router.error('Sampling failed - missing metrics: ' + ', '.join(missing))
                    time.sleep(settings.watcher.watch_interval)
                    continue

                result = self.evaluator.evaluate(metrics)

                if result['reasons']:
                    self.router.warn('Evaluation flags:')
                    for reason in result['reasons']:
                        self.router.warn('- ' + reason)

                action, minutes = self.decideAction(result, metrics)
                self.action.perform(action, minutes=minutes)

                time.sleep(settings.watcher.watch_interval)
        except KeyboardInterrupt:
            self.router.info(settings.messages.shutdown)
        finally:
            if self.server is not None:
                self.server.closeBridge()
            if self.panel is not None:
                self.panel.close()


def main():
    ServerWatcher().run()


if __name__ == '__main__':
    main()
