import asyncio
from datetime import datetime, timedelta

from calagoapi.utils.exceptions import CalagoAPIError
from hungerbridge import HungerBridgeError
from hungercore.utils import snapDateTime


class ActionPerformer:
    def __init__(self, server, router, config, webhook=None, oxide_id='', server_name=''):
        self.server = server
        self.router = router
        self.config = config
        self.webhook = webhook
        self.oxide_id = oxide_id
        self.server_name = server_name
        self.timezone = router.tz
        self.restart_failure_reported = False

    async def notifyWebhook(self, event, **context):
        if self.webhook is None:
            return
        payload = {'oxide_id': self.oxide_id, 'server': self.server_name, **context}
        try:
            await self.webhook.send(event=event, **payload)
        except Exception as error:
            self.router.error(f'Could not send HungerNet Bot webhook event {event}: {error}')

    async def _broadcast(self, message, **context):
        # A lagging or offline server must not stop the countdown, so failures are only logged.
        try:
            await asyncio.to_thread(self.router.broadcast, message, **context)
        except HungerBridgeError as error:
            self.router.warn(f'Could not broadcast to players: {error}')

    async def _wait_until_ready(self):
        for wait in (self.server.waitForOnline, self.server.waitForBridge):
            ready = await asyncio.to_thread(
                wait,
                timeout=self.config.restart_timeout,
                interval=self.config.restart_online_interval,
            )
            if not ready:
                return False
        return True

    async def perform(self, action, minutes=None, recovery_check=None, recovery_interval=None):
        if action == 'restart_now':
            return await self.restartNow()
        if action == 'schedule_restart':
            return await self.scheduleRestart(
                minutes,
                recovery_check=recovery_check,
                recovery_interval=recovery_interval,
            )
        if action == 'none':
            self.router.info(self.router.messages.no_restart)
            return True
        raise ValueError('Unknown action: ' + str(action))

    async def restartNow(self):
        self.router.info(self.router.messages.immediate_restart)
        try:
            await asyncio.to_thread(self.server.restart)
            self.router.info(self.router.messages.restart_action_sent)
            await self.notifyWebhook('restartActionSent')

            await asyncio.sleep(self.config.restart_wait_seconds)
            ready = await self._wait_until_ready()
        except (CalagoAPIError, HungerBridgeError) as error:
            self.router.error(f'The restart could not be completed: {error}')
            ready = False

        if ready:
            self.router.info(self.router.messages.server_back_online)
            try:
                await asyncio.to_thread(self.router.destination, self.router.messages.server_back_online_log)
            except HungerBridgeError as error:
                self.router.warn(f'Could not write to the server log: {error}')
            self.restart_failure_reported = False
            await self.notifyWebhook('serverBackOnline')
            return True

        self.router.error(self.router.messages.server_failed_restart)
        # Oxide keeps retrying a failed restart; alert once until one succeeds.
        if not self.restart_failure_reported:
            self.restart_failure_reported = True
            await self.notifyWebhook('serverFailedRestart')
        return False

    async def scheduleRestart(self, minimum_minutes, *, recovery_check=None, recovery_interval=None):
        now = datetime.now(tz=self.timezone)
        target = now + timedelta(minutes=minimum_minutes)
        snap_minutes = self.config.snap_minutes or ()
        countdown_minutes = self.config.countdown_minutes or ()

        if snap_minutes:
            target = snapDateTime(target, snap_minutes)

        time_string = target.strftime('%I:%M %p')
        self.router.info(self.router.messages.scheduled, time=time_string)
        await self._broadcast(self.router.messages.broadcast_restart_at, time=time_string)
        await self.notifyWebhook('restartScheduled', time=time_string)

        loop = asyncio.get_running_loop()
        interval = max(1, recovery_interval or self.config.watch_interval)
        next_recovery_check = loop.time() + interval
        announced_minutes = set()
        announced_seconds = set()
        while datetime.now(tz=self.timezone) < target:
            if recovery_check is not None and loop.time() >= next_recovery_check:
                if await recovery_check():
                    await self._cancelScheduledRestart(time_string)
                    return False
                next_recovery_check = loop.time() + interval

            remaining = target - datetime.now(tz=self.timezone)
            remaining_seconds = max(0, int(remaining.total_seconds()))
            remaining_minutes = remaining_seconds // 60

            if remaining_minutes in countdown_minutes and remaining_minutes not in announced_minutes:
                plural = '' if remaining_minutes == 1 else 's'
                message = self.router.messages.minute_template
                await self._broadcast(message, n=remaining_minutes, s=plural)
                self.router.origin(message, n=remaining_minutes, s=plural)
                announced_minutes.add(remaining_minutes)

            if 0 < remaining_seconds <= 10 and remaining_seconds not in announced_seconds:
                await self._broadcast(self.router.messages.second_template, n=remaining_seconds, s='')
                self.router.origin(self.router.messages.second_template, n=remaining_seconds, s='')
                announced_seconds.add(remaining_seconds)

            await asyncio.sleep(1)

        if recovery_check is not None and await recovery_check():
            await self._cancelScheduledRestart(time_string)
            return False

        return await self.restartNow()

    async def _cancelScheduledRestart(self, time_string):
        message = self.router.messages.scheduled_restart_cancelled
        self.router.info(message)
        await self._broadcast(message)
        await self.notifyWebhook('restartCancelled', time=time_string)
