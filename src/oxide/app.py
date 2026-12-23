import asyncio
import logging

from hungercore import utils
from hungercore.webhook import AsyncWebhookClient

from .connection import setupServer
from .evaluator import Evaluator
from .metricfetcher import MetricFetcher
from .actionperformer import ActionPerformer
from .router import Router
from .settings import ConfigurationError, settings
from .templatepolicy import getServerContext, getTemplateSources, withCallArguments


logger = logging.getLogger(__name__)

RETRY_SECONDS = 30
MAX_RETRY_SECONDS = 300


class OxideServerInstance:
    def __init__(self, server_config, webhook):
        self.server_config = server_config
        self.webhook = webhook
        self.panel = None
        self.server = None
        self.router = None
        self.fetcher = None
        self.profile = settings.evaluation_profiles[server_config.evaluation_profile]
        self.template_sources = withCallArguments([
            getServerContext(server_config),
            *getTemplateSources(
                settings.config,
                settings.logging,
                settings.messages,
                self.profile,
            ),
        ])
        self.evaluator = Evaluator(
            self.profile,
            settings.messages,
            template_sources=self.template_sources,
        )
        self.action = None
        self.consecutive_failures = 0
        self.failed_attempts = 0
        self.reported_failure = None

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
        except Exception as error:
            logger.error(
                'Could not send HungerNet Bot webhook event %s for %s: %s: %s',
                event,
                self.server_config.oxide_id,
                type(error).__name__,
                error,
            )

    async def _reportFailure(self, event, **context):
        # Retries repeat the same failure; notify once until the server works again.
        if self.reported_failure == event:
            return
        self.reported_failure = event
        await self.notifyWebhook(event, **context)

    async def connect(self):
        try:
            self.panel, self.server = await asyncio.to_thread(setupServer, self.server_config)
        except Exception as error:
            logger.error('Oxide startup failed for %s: %s', self.server_config.oxide_id, error)
            await self._reportFailure('validation_fail')
            raise

    def startup(self):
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
        health_delay = (
            self.profile.low_gap_minutes
            if gap <= self.profile.threshold_low_gap
            else self.profile.high_gap_minutes
        )

        if players <= self.profile.player_neutral_limit:
            player_delay = self.profile.player_low_delay_minutes
        elif players <= self.profile.player_medium_limit:
            player_delay = self.profile.player_medium_delay_minutes
        else:
            player_delay = self.profile.player_high_delay_minutes

        return 'schedule_restart', max(health_delay, player_delay)

    def _has_sustained_failure(self, result):
        if result['score'] > 0:
            self.consecutive_failures += 1
        else:
            self.consecutive_failures = 0
        return self.consecutive_failures >= self.profile.restart_unhealthy_evaluations

    async def _sample_evaluation(self):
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
            await self._reportFailure('sampling_fail')
            return None
        if self.reported_failure == 'sampling_fail':
            self.reported_failure = None

        result = self.evaluator.evaluate(metrics)
        self.router.debug(f'Evaluation result: {result!r}')
        if result['reasons']:
            self.router.warn('Evaluation flags:')
            for reason in result['reasons']:
                self.router.warn('- ' + reason)
        return metrics, result

    async def supervise(self):
        '''Keeps this server monitored, so that its failures never stop the other servers.'''
        while True:
            try:
                await self.run()
            except ConfigurationError:
                raise
            except Exception:
                delay = min(RETRY_SECONDS * 2 ** min(self.failed_attempts, 10), MAX_RETRY_SECONDS)
                self.failed_attempts += 1
                logger.warning('Retrying %s in %d seconds.', self.server_config.oxide_id, delay)
                await asyncio.sleep(delay)

    async def run(self):
        self.consecutive_failures = 0
        await self.connect()

        try:
            self.startup()
            if self.reported_failure != 'unexpectedError':
                self.reported_failure = None
                await self.notifyWebhook('oxide_started')
            while True:
                await self._watch()
                self.failed_attempts = 0
                # Only metrics that arrive again end a sampling failure.
                if self.reported_failure != 'sampling_fail':
                    self.reported_failure = None
                await asyncio.sleep(self.profile.watch_interval)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            logger.exception('Unexpected error while monitoring %s.', self.server_config.oxide_id)
            await self._reportFailure('unexpectedError', error=str(error))
            raise
        finally:
            await asyncio.to_thread(self.server.closeBridge)
            await asyncio.to_thread(self.panel.close)

    async def _watch(self):
        '''Runs one evaluation and the action it calls for.'''
        evaluation = await self._sample_evaluation()
        if evaluation is None:
            self.consecutive_failures = 0
            return

        metrics, result = evaluation
        sustained = self._has_sustained_failure(result)
        if result['score'] > 0 and not sustained:
            self.router.debug(
                f'Restart condition confirmed on {self.consecutive_failures} of '
                f'{self.profile.restart_unhealthy_evaluations} consecutive evaluations.'
            )
            return

        action, minutes = self.decideAction(result, metrics)
        self.router.debug(f'Selected action: {action!r}; delay: {minutes!r}')
        if action != 'schedule_restart':
            await self.action.perform(action, minutes=minutes)
            return

        recovery_evaluations = 0

        async def recovery_check():
            nonlocal recovery_evaluations
            evaluation = await self._sample_evaluation()
            if evaluation is None:
                recovery_evaluations = 0
                return False
            _, recovery_result = evaluation
            if recovery_result['score'] == 0:
                recovery_evaluations += 1
            else:
                recovery_evaluations = 0
            return recovery_evaluations >= self.profile.restart_recovery_evaluations

        await self.action.perform(
            action,
            minutes=minutes,
            recovery_check=recovery_check,
            recovery_interval=self.profile.watch_interval,
        )
        self.consecutive_failures = 0


class Oxide:
    def __init__(self):
        settings.load()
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
        # Every task here ends only on a configuration error, so return once none is left to monitor.
        await asyncio.gather(
            *(instance.supervise() for instance in self.instances),
            return_exceptions=True,
        )
        raise ConfigurationError('No server has a complete configuration.')


def main():
    try:
        asyncio.run(Oxide().run())
    except ConfigurationError as error:
        logger.error('Oxide stopped: %s', error)
        raise SystemExit(1) from None
    except KeyboardInterrupt:
        for server in settings.servers:
            logger.info('Oxide shutdown requested for %s.', server.oxide_id)


if __name__ == '__main__':
    main()
