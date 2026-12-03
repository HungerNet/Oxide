import time
from datetime import datetime, timedelta


class ActionPerformer:
    def __init__(self, server, router, config, webhook=None):
        self.server = server
        self.router = router
        self.config = config
        self.webhook = webhook
        self.timezone = router.tz

    def notifyWebhook(self, event, **context):
        if self.webhook is None:
            return

        payload = {'server': self.router.config.server_name, **context}
        try:
            self.webhook.send(event=event, **payload)
        except Exception as error:
            self.router.error(f'Could not send HungerNet Bot webhook event {event}: {error}')

    def perform(self, action, minutes=None):
        if action == 'restart_now':
            return self.restartNow()

        if action == 'schedule_restart':
            return self.scheduleRestart(minutes)

        if action == 'none':
            self.router.info('The server does not need to restart.')
            return True

        raise ValueError('Unknown action: ' + str(action))

    def restartNow(self):
        self.router.info('Restarting immediately.')
        self.server.restart()
        self.router.info('Restart action sent. Waiting...')
        self.notifyWebhook('restartActionSent')

        time.sleep(self.config.restart_wait_seconds)

        if self.server.waitForOnline(
            timeout=self.config.restart_timeout,
            interval=self.config.restart_online_interval,
        ):
            if self.server.waitForBridge(
                timeout=self.config.restart_timeout,
                interval=self.config.restart_online_interval,
            ):
                self.router.info('Server is back online.')
                self.router.destination('ServerWatcher successfully restarted the server.')
                self.notifyWebhook('serverBackOnline')
                return True

        self.router.error('Server failed to restart.')
        self.notifyWebhook('serverFailedRestart')
        return False

    def scheduleRestart(self, minimum_minutes):
        now = datetime.now(tz=self.timezone)
        target = now + timedelta(minutes=minimum_minutes)

        if self.config.snap_minutes:
            snap_minutes = sorted(set(self.config.snap_minutes))
            snap_step = snap_minutes[-1] if snap_minutes else 30
            target = target.replace(second=0, microsecond=0)
            remainder = target.minute % snap_step
            if remainder:
                target = target + timedelta(minutes=snap_step - remainder)

            if target <= now:
                target = target + timedelta(minutes=snap_step)

        time_string = target.strftime('%I:%M %p')
        self.router.info('Scheduling restart for ' + time_string)
        self.router.broadcast('[Server Watcher] The server will restart at ' + time_string)
        self.notifyWebhook('restartScheduled', time=time_string)

        announced_minutes = set()
        announced_seconds = set()

        while datetime.now(tz=self.timezone) < target:
            remaining = target - datetime.now(tz=self.timezone)
            remaining_seconds = max(0, int(remaining.total_seconds()))

            remaining_minutes = remaining_seconds // 60
            if remaining_minutes in self.config.snap_minutes and remaining_minutes not in announced_minutes:
                plural = '' if remaining_minutes == 1 else 's'
                message = f'[Server Watcher] Restart in {remaining_minutes} minute{plural}!'
                self.router.broadcast(message)
                self.router.origin(message)
                announced_minutes.add(remaining_minutes)

            if remaining_seconds <= 10 and remaining_seconds > 0 and remaining_seconds not in announced_seconds:
                plural = '' if remaining_seconds == 1 else 's'
                message = f'[Server Watcher] Restarting in {remaining_seconds} second{plural}!'
                self.router.broadcast(message)
                self.router.origin(message)
                announced_seconds.add(remaining_seconds)

            time.sleep(1)

        return self.restartNow()
