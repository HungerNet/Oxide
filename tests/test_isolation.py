import asyncio
from datetime import timezone
from types import SimpleNamespace

import pytest
from calagoapi.utils.exceptions import CalagoAPIError
from hungerbridge import HungerBridgeError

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

    run_oxide(monkeypatch, [smp, creative], setup, lambda: checks > 20)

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
