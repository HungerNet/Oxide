import asyncio
import math
from datetime import datetime, timedelta

from calagoapi.utils.exceptions import CalagoAPIError
from hungerbridge import HungerBridgeError
from hungercore.utils import snapDateTime

# The last recovery check starts this long before a restart, and none starts in its final seconds.
LAST_CHECK_SECONDS = 30
FINAL_SECONDS = 10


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

        previous = math.ceil((target - now).total_seconds()) + 1
        time_string = target.strftime('%I:%M %p')
        zone = target.strftime('%Z')
        self.router.info(self.router.messages.scheduled, time=time_string, zone=zone)
        await self._broadcast(self.router.messages.broadcast_restart_at, time=time_string, zone=zone)
        await self.notifyWebhook('restartScheduled', time=time_string)

        loop = asyncio.get_running_loop()
        interval = max(1, recovery_interval or self.config.watch_interval)
        next_check = loop.time() + interval
        last_check_started = False
        # Checks take several seconds, so they run next to the countdown instead of holding it up.
        check = None
        try:
            while (remaining := self._secondsUntil(target)) > 0:
                if check is not None and check.done():
                    if check.result():
                        await self._cancelScheduledRestart(time_string)
                        return False
                    check = None
                    next_check = loop.time() + interval

                if recovery_check is not None and check is None and remaining > FINAL_SECONDS:
                    is_last = remaining <= LAST_CHECK_SECONDS
                    if loop.time() >= next_check or (is_last and not last_check_started):
                        last_check_started = is_last
                        check = asyncio.create_task(recovery_check())

                previous = await self._countDown(target, previous, countdown_minutes)

            if check is not None and check.done() and check.result():
                await self._cancelScheduledRestart(time_string)
                return False
        finally:
            if check is not None:
                check.cancel()

        return await self.restartNow()

    async def _countDown(self, target, previous, countdown_minutes):
        '''Announces the marks that were reached since the previous call, and waits a second.'''
        # Announce a mark only once it is reached, that is, passed since the previous check.
        seconds = math.ceil(self._secondsUntil(target))
        minutes = math.ceil(seconds / 60)
        if minutes in countdown_minutes and minutes * 60 < previous:
            await self._announce(self.router.messages.minute_template, minutes)
        if 0 < seconds <= 10 and seconds < previous:
            await self._announce(self.router.messages.second_template, seconds)

        # Wake when the next whole second is reached.
        await asyncio.sleep(max(0, self._secondsUntil(target)) % 1 or 0.01)
        return seconds

    def _secondsUntil(self, target):
        return (target - datetime.now(tz=self.timezone)).total_seconds()

    async def _announce(self, template, n):
        plural = '' if n == 1 else 's'
        await self._broadcast(template, n=n, s=plural)
        self.router.origin(template, n=n, s=plural)

    async def _cancelScheduledRestart(self, time_string):
        message = self.router.messages.scheduled_restart_cancelled
        self.router.info(message)
        await self._broadcast(message)
        await self.notifyWebhook('restartCancelled', time=time_string)
