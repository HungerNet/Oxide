import asyncio
import time
from datetime import timezone
from types import SimpleNamespace

import pytest
from calagoapi.utils.exceptions import CalagoAPIError
from hungerbridge import HungerBridgeError

import oxide.actionperformer as actionperformer
import oxide.app as app
from oxide.actionperformer import ActionPerformer
from oxide.connection import ConfigurationError


class FakeWebhook:
    def __init__(self):
        self.events = []

    async def send(self, event, **payload):
        self.events.append((payload['oxide_id'], event))


class FakeRouter:
    tz = timezone.utc
    messages = SimpleNamespace(
        scheduled='scheduled',
        broadcast_restart_at='restart at',
        second_template='seconds',
        minute_template='minutes',
        immediate_restart='immediate',
        restart_action_sent='sent',
        server_back_online='online',
        server_back_online_log='online log',
        server_failed_restart='failed',
        scheduled_restart_cancelled='cancelled',
    )

    def broadcast(self, message, **context):
        raise HungerBridgeError('HTTP 504 command_timeout')

    destination = broadcast

    def _record(self, message, **context):
        pass

    info = warn = error = debug = origin = _record


class FakeServer:
    def __init__(self, restart_error=None):
        self.restarts = 0
        self.restart_error = restart_error

    def restart(self):
        self.restarts += 1
        if self.restart_error:
            raise self.restart_error

    def waitForOnline(self, timeout, interval):
        return True

    waitForBridge = waitForOnline

    def closeBridge(self):
        pass


def make_performer(server, webhook):
    config = SimpleNamespace(
        snap_minutes=None,
        countdown_minutes=[],
        watch_interval=300,
        restart_wait_seconds=0,
        restart_timeout=1,
        restart_online_interval=1,
    )
    return ActionPerformer(server, FakeRouter(), config, webhook, 'smp', 'SMP')


def make_instance(oxide_id, webhook):
    instance = app.OxideServerInstance.__new__(app.OxideServerInstance)
    instance.server_config = SimpleNamespace(oxide_id=oxide_id, display_name=oxide_id)
    instance.webhook = webhook
    instance.profile = SimpleNamespace(watch_interval=0)
    instance.failed_attempts = 0
    instance.reported_failure = None
    instance.startup = lambda: None
    return instance


def run_oxide(monkeypatch, instances, setup, until):
    monkeypatch.setattr(app, 'setupServer', setup)
    monkeypatch.setattr(app, 'RETRY_SECONDS', 0.001)
    monkeypatch.setattr(app, 'MAX_RETRY_SECONDS', 0.001)
    monkeypatch.setattr(app.settings.logging, 'enable_terminal_clearing', False)
    oxide = app.Oxide.__new__(app.Oxide)
    oxide.instances = instances

    async def run_test():
        task = asyncio.create_task(oxide.run())
        async with asyncio.timeout(5):
            while not until():
                assert not task.done(), task.exception()
                await asyncio.sleep(0.001)
        task.cancel()

    asyncio.run(run_test())


def connected():
    return SimpleNamespace(close=lambda: None), FakeServer()


def testOfflineServerIsRetriedWithoutStoppingOthers(monkeypatch):
    webhook = FakeWebhook()
    smp, creative = make_instance('smp', webhook), make_instance('creative', webhook)
    checks = {'smp': 0, 'creative': 0}
    attempts = 0

    def setup(config):
        nonlocal attempts
        if config.oxide_id == 'creative':
            attempts += 1
            if attempts <= 3:
                raise CalagoAPIError('HungerBridge is unreachable')
        return connected()

    for instance in (smp, creative):
        async def watch(oxide_id=instance.server_config.oxide_id):
            checks[oxide_id] += 1
        instance._watch = watch

    run_oxide(monkeypatch, [smp, creative], setup, lambda: checks['smp'] > 3 and checks['creative'] > 3)

    assert attempts == 4
    assert webhook.events.count(('creative', 'validation_fail')) == 1
    assert webhook.events.count(('creative', 'oxide_started')) == 1
    assert webhook.events.count(('smp', 'oxide_started')) == 1


def testRepeatedMonitoringErrorIsReportedOnceAndOthersContinue(monkeypatch):
    webhook = FakeWebhook()
    smp, creative = make_instance('smp', webhook), make_instance('creative', webhook)
    checks = {'smp': 0, 'creative': 0}

    async def healthy():
        checks['smp'] += 1

    async def broken():
        checks['creative'] += 1
        raise RuntimeError('boom')

    smp._watch, creative._watch = healthy, broken

    run_oxide(
        monkeypatch, [smp, creative], lambda config: connected(),
        lambda: checks['smp'] > 3 and checks['creative'] > 3,
    )

    assert webhook.events.count(('creative', 'unexpectedError')) == 1
    assert webhook.events.count(('creative', 'oxide_started')) == 1


def testIncompleteServerIsSkippedWhileOthersRun(monkeypatch):
    webhook = FakeWebhook()
    smp, creative = make_instance('smp', webhook), make_instance('creative', webhook)
    checks = 0
    attempts = 0

    async def watch():
        nonlocal checks
        checks += 1

    smp._watch = watch

    def setup(config):
        nonlocal attempts
        if config.oxide_id == 'creative':
            attempts += 1
            raise ConfigurationError('Set server-id')
        return connected()

    run_oxide(monkeypatch, [smp, creative], setup, lambda: checks > 20 and attempts)

    assert attempts == 1


def testOxideExitsWhenNoServerIsConfigured(monkeypatch):
    def setup(config):
        raise ConfigurationError('Set server-id')

    monkeypatch.setattr(app, 'setupServer', setup)
    monkeypatch.setattr(app.settings.logging, 'enable_terminal_clearing', False)
    oxide = app.Oxide.__new__(app.Oxide)
    oxide.instances = [make_instance('smp', None), make_instance('creative', None)]
    monkeypatch.setattr(app, 'Oxide', lambda: oxide)

    with pytest.raises(SystemExit) as stopped:
        app.main()

    assert stopped.value.code == 1


def testStartupErrorAfterConnectingIsReportedAndClosesConnections(monkeypatch):
    webhook = FakeWebhook()
    instance = make_instance('smp', webhook)
    closed = []

    def startup():
        raise KeyError('missing template value')

    instance.startup = startup
    panel = SimpleNamespace(close=lambda: closed.append('panel'))

    run_oxide(monkeypatch, [instance], lambda config: (panel, FakeServer()), lambda: len(closed) > 2)

    assert webhook.events == [('smp', 'unexpectedError')]


def testFailedBroadcastsDoNotStopAScheduledRestart():
    webhook, server = FakeWebhook(), FakeServer()
    performer = make_performer(server, webhook)

    assert asyncio.run(performer.scheduleRestart(1 / 60)) is True

    assert server.restarts == 1
    assert [event for _, event in webhook.events] == [
        'restartScheduled', 'restartActionSent', 'serverBackOnline',
    ]


def testRejectedRestartIsReportedOnceUntilOneSucceeds():
    webhook, server = FakeWebhook(), FakeServer(CalagoAPIError('502 Bad Gateway'))
    performer = make_performer(server, webhook)

    async def run_test():
        assert await performer.restartNow() is False
        assert await performer.restartNow() is False
        server.restart_error = None
        assert await performer.restartNow() is True
        server.restart_error = CalagoAPIError('502 Bad Gateway')
        assert await performer.restartNow() is False

    asyncio.run(run_test())

    assert [event for _, event in webhook.events] == [
        'serverFailedRestart', 'restartActionSent', 'serverBackOnline', 'serverFailedRestart',
    ]


def testRecoveryChecksDoNotHoldUpTheCountdown(monkeypatch):
    monkeypatch.setattr(actionperformer, 'LAST_CHECK_SECONDS', 3)
    monkeypatch.setattr(actionperformer, 'FINAL_SECONDS', 2)
    webhook, server = FakeWebhook(), FakeServer()
    performer = make_performer(server, webhook)
    announced, checks, restarted = [], [], []
    performer.router.origin = lambda message, n, s: announced.append(n)
    server.restart = lambda: restarted.append(time.monotonic())

    async def check():
        checks.append(time.monotonic())
        await asyncio.sleep(1.5)
        return False

    started = time.monotonic()
    assert asyncio.run(performer.scheduleRestart(6 / 60, recovery_check=check, recovery_interval=1)) is True

    assert announced == [6, 5, 4, 3, 2, 1]
    assert 5.9 < restarted[0] - started < 7
    # The second check only starts if the first one ends before the final seconds.
    assert len(checks) in (1, 2)
    assert all(checked - started < 4.5 for checked in checks)


def testLastRecoveryCheckRunsBeforeTheFinalSeconds(monkeypatch):
    monkeypatch.setattr(actionperformer, 'LAST_CHECK_SECONDS', 2)
    monkeypatch.setattr(actionperformer, 'FINAL_SECONDS', 1)
    webhook, server = FakeWebhook(), FakeServer()
    performer = make_performer(server, webhook)

    async def recovered():
        return True

    assert asyncio.run(performer.scheduleRestart(3 / 60, recovery_check=recovered)) is False
    assert server.restarts == 0
    assert [event for _, event in webhook.events] == ['restartScheduled', 'restartCancelled']


def testUnfinishedRecoveryCheckDoesNotDelayTheRestart(monkeypatch):
    monkeypatch.setattr(actionperformer, 'LAST_CHECK_SECONDS', 2)
    monkeypatch.setattr(actionperformer, 'FINAL_SECONDS', 1)
    webhook, server = FakeWebhook(), FakeServer()
    performer = make_performer(server, webhook)
    cancelled = []

    async def stuck():
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancelled.append(True)
            raise

    assert asyncio.run(performer.scheduleRestart(2 / 60, recovery_check=stuck)) is True
    assert server.restarts == 1
    assert cancelled == [True]


def testSamplingFailureIsReportedOnceUntilMetricsArrive(monkeypatch):
    webhook = FakeWebhook()
    instance = make_instance('smp', webhook)
    instance.router = FakeRouter()
    instance.router.messages = None
    instance.profile = SimpleNamespace(
        watch_interval=0, sample_duration=0, sample_interval=0, sample_outlier_drop=0,
    )
    instance.evaluator = SimpleNamespace(evaluate=lambda metrics: {'score': 0, 'reasons': []})
    good = {'ram_gib': 1, 'cpu_percent': 1, 'uptime_seconds': 1, 'tps': 20, 'players': 0}
    bad = {**good, 'tps': None}
    snapshots = [bad, bad, good, good, bad, bad]
    instance.fetcher = SimpleNamespace(snapshot=lambda **options: snapshots.pop(0))
    instance.consecutive_failures = 0
    instance.action = SimpleNamespace(perform=lambda action, minutes: asyncio.sleep(0))
    instance.decideAction = lambda result, metrics: ('none', None)
    instance.profile.restart_unhealthy_evaluations = 2

    watch = instance._watch
    counted = []

    async def counting_watch():
        if snapshots:
            await watch()
        counted.append(True)

    instance._watch = counting_watch
    run_oxide(monkeypatch, [instance], lambda config: connected(), lambda: len(counted) > 8)

    assert webhook.events == [('smp', 'oxide_started'), ('smp', 'sampling_fail'), ('smp', 'sampling_fail')]


def testUnreachableBotIsLoggedInOneLine(caplog):
    class UnreachableWebhook:
        async def send(self, event, **payload):
            raise ConnectionError('refused')

    asyncio.run(make_instance('smp', UnreachableWebhook()).notifyWebhook('oxide_started'))

    assert [record.getMessage() for record in caplog.records] == [
        'Could not send HungerNet Bot webhook event oxide_started for smp: ConnectionError: refused',
    ]
    assert caplog.records[0].exc_info is None
