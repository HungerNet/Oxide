import asyncio
import logging

from calagoapi.utils.exceptions import CalagoAPIError
from hungercore import utils
from hungercore.webhook import AsyncWebhookClient

from .connection import setupServer
from .evaluator import Evaluator
from .metricfetcher import MetricFetcher
from .actionperformer import ActionPerformer
from .router import Router
from .settings import settings


logger = logging.getLogger(__name__)


class OxideServerInstance:
    def __init__(self, server_config, webhook):
        self.server_config = server_config
        self.webhook = webhook
        self.panel = None
        self.server = None
        self.router = None
        self.fetcher = None
        self.profile = settings.evaluation_profiles[server_config.evaluation_profile]
        self.evaluator = Evaluator(self.profile, settings.messages)
        self.action = None

    async def notifyWebhook(self, event, **context):
        if self.webhook is None:
            return
        payload = {
            'oxide_id': self.server_config.oxide_id,
            'server': self.server_config.display_name,
            **context,
        }
        try:
            await self.webhook.send(event=event, **payload)
        except Exception:
            logger.exception(
                'Could not send HungerNet Bot webhook event %s for %s.',
                event,
                self.server_config.oxide_id,
            )

    async def startup(self):
        try:
            self.panel, self.server = await asyncio.to_thread(setupServer, self.server_config)
        except Exception:
            await self.notifyWebhook('validation_fail')
            raise
        self.router = Router(self.server, self.server_config, self.profile)
        self.fetcher = MetricFetcher(self.server)
        self.action = ActionPerformer(
            self.server,
            self.router,
            self.profile,
            self.webhook,
            self.server_config.oxide_id,
            self.server_config.display_name,
        )
        self.router.info(settings.messages.startup)

    def decideAction(self, result, metrics):
        score = result['score']
        uptime = metrics['uptime_seconds']
        players = metrics['players']
        if score == 0:
            return 'none', None
        if uptime is not None:
            uptime_minutes = uptime / 60
            if uptime_minutes < self.profile.threshold_min_uptime:
                return 'none', None
        if players == 0:
            return 'restart_now', None
        gap = score
        if gap <= self.profile.threshold_low_gap:
            return 'schedule_restart', self.profile.low_gap_minutes
        return 'schedule_restart', self.profile.high_gap_minutes

    async def run(self):
        try:
            await self.startup()
            await self.notifyWebhook('oxide_started')
        except CalagoAPIError as error:
            logger.fatal('Oxide startup failed for %s: %s', self.server_config.oxide_id, error)
            raise

        try:
            while True:
                self.router.debug('Collecting server metrics.')
                metrics = await asyncio.to_thread(
                    self.fetcher.snapshot,
                    duration=self.profile.sample_duration,
                    interval=self.profile.sample_interval,
                    drop_outliers=self.profile.sample_outlier_drop,
                )
                self.router.debug(f'Metrics snapshot: {metrics!r}')

                missing = [
                    name
                    for name in ('ram_gib', 'cpu_percent', 'uptime_seconds', 'tps', 'players')
                    if metrics[name] is None
                ]
                if missing:
                    self.router.error(settings.messages.sampling_failure, metrics=', '.join(missing))
                    await self.notifyWebhook('sampling_fail')
                    await asyncio.sleep(self.profile.watch_interval)
                    continue

                result = self.evaluator.evaluate(metrics)
                self.router.debug(f'Evaluation result: {result!r}')
                if result['reasons']:
                    self.router.warn('Evaluation flags:')
                    for reason in result['reasons']:
                        self.router.warn('- ' + reason)

                action, minutes = self.decideAction(result, metrics)
                self.router.debug(f'Selected action: {action!r}; delay: {minutes!r}')
                await self.action.perform(action, minutes=minutes)
                await asyncio.sleep(self.profile.watch_interval)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            await self.notifyWebhook('unexpectedError', error=str(error))
            self.router.fatal(f'Oxide stopped after an unexpected error: {error}')
            raise
        finally:
            if self.server is not None:
                await asyncio.to_thread(self.server.closeBridge)
            if self.panel is not None:
                await asyncio.to_thread(self.panel.close)


class Oxide:
    def __init__(self):
        self.webhook = None
        if settings.config.bot_webhook_enabled:
            self.webhook = AsyncWebhookClient(
                url=settings.config.bot_webhook_url,
                token=settings.config.bot_webhook_token,
            )
        self.instances = [OxideServerInstance(server, self.webhook) for server in settings.servers]

    async def run(self):
        print('Oxide is running!')
        if settings.logging.enable_terminal_clearing:
            await asyncio.to_thread(utils.clear)
        await asyncio.gather(*(instance.run() for instance in self.instances))


def main():
    try:
        asyncio.run(Oxide().run())
    except KeyboardInterrupt:
        for server in settings.servers:
            logger.info('Oxide shutdown requested for %s.', server.oxide_id)


if __name__ == '__main__':
    main()
