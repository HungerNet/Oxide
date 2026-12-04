import time
import logging

from calagoapi.utils.exceptions import CalagoAPIError
from hungercore import utils
from hungercore.webhook import WebhookClient

from .connection import setupServer
from .evaluator import Evaluator
from .metricfetcher import MetricFetcher
from .actionperformer import ActionPerformer
from .router import Router
from .settings import settings


logger = logging.getLogger(__name__)


class Oxide:
    def __init__(self):
        self.panel = None
        self.server = None
        self.router = None
        self.fetcher = None
        self.evaluator = Evaluator(settings.evaluation, settings.messages)
        self.action = None
        self.webhook = None
        if settings.config.bot_webhook_enabled:
            self.webhook = WebhookClient(
                url=settings.config.bot_webhook_url,
                token=settings.config.bot_webhook_token,
            )

    def notifyWebhook(self, event, **context):
        if self.webhook is None:
            return

        payload = {'server': settings.config.server_name, **context}
        try:
            self.webhook.send(event=event, **payload)
        except Exception:
            logger.exception('Could not send HungerNet Bot webhook event %s.', event)

    def startup(self):
        try:
            self.panel, self.server = setupServer()
        except Exception:
            self.notifyWebhook('validation_fail')
            raise
        self.router = Router(self.server)
        self.fetcher = MetricFetcher(self.server)
        self.action = ActionPerformer(self.server, self.router, settings.watcher, self.webhook)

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
        print('Oxide is running!')
        if settings.logging.enable_terminal_clearing:
            utils.clear()

        try:
            self.startup()
            self.notifyWebhook('oxide_started')
        except CalagoAPIError as error:
            logger.fatal('Oxide startup failed: %s', error)
            logger.error('Update the required values in %s/config.yaml and restart.', settings.config_dir)
            raise SystemExit(1) from None

        try:
            while True:
                self.router.debug('Collecting server metrics.')
                metrics = self.fetcher.snapshot(
                    duration=settings.evaluation.sample_duration,
                    interval=settings.evaluation.sample_interval,
                    drop_outliers=settings.evaluation.sample_outlier_drop,
                )
                self.router.debug(f'Metrics snapshot: {metrics!r}')

                missing = [name for name in ('ram_gib', 'cpu_percent', 'uptime_seconds', 'tps', 'players')
                           if metrics[name] is None]
                if missing:
                    self.router.error(settings.messages.sampling_failure, metrics=', '.join(missing))
                    self.notifyWebhook('sampling_fail')
                    time.sleep(settings.watcher.watch_interval)
                    continue

                result = self.evaluator.evaluate(metrics)
                self.router.debug(f'Evaluation result: {result!r}')

                if result['reasons']:
                    self.router.warn('Evaluation flags:')
                    for reason in result['reasons']:
                        self.router.warn('- ' + reason)

                action, minutes = self.decideAction(result, metrics)
                self.router.debug(f'Selected action: {action!r}; delay: {minutes!r}')
                self.action.perform(action, minutes=minutes)

                time.sleep(settings.watcher.watch_interval)
        except Exception as error:
            self.notifyWebhook('unexpectedError', error=str(error))
            self.router.fatal(f'Oxide stopped after an unexpected error: {error}')
            raise
        except KeyboardInterrupt:
            self.router.info(settings.messages.shutdown)
        finally:
            if self.server is not None:
                self.server.closeBridge()
            if self.panel is not None:
                self.panel.close()


def main():
    Oxide().run()


if __name__ == '__main__':
    main()
