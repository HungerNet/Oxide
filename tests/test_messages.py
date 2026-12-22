import asyncio
import re
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

import oxide.actionperformer as actionperformer
from oxide.actionperformer import ActionPerformer
from oxide.app import OxideServerInstance
from oxide.router import Router
from oxide.settings import settings


GUIDE = Path(actionperformer.__file__).parent / 'defaultconfigs' / 'messages.yaml'
CALLER_VALUES = {'time': '03:30 PM', 'zone': 'CST', 'value': 1, 'threshold': 1, 'metrics': 'tps', 'n': 5, 's': 's'}


class FakeClock:
    '''Virtual time: sleeping moves the clock instead of waiting.'''

    def __init__(self, start):
        self.current = start

    def now(self, tz=None):
        return self.current.astimezone(tz)

    async def sleep(self, seconds):
        self.current += timedelta(seconds=seconds)


class FakeServer:
    def __init__(self):
        self.shown = []
        self.bridge = SimpleNamespace(
            broadcast=lambda message, prefix: self.shown.append(re.sub('§.', '', prefix + message)),
            log=lambda *args, **kwargs: None,
        )


@pytest.fixture
def router(monkeypatch, tmp_path):
    monkeypatch.setattr(settings.logging, 'log_path', str(tmp_path))
    return Router(FakeServer(), settings.servers[0], settings.evaluation_profiles['default'])


def schedule(monkeypatch, router, start, minutes, **config):
    clock = FakeClock(start)
    server = router.router.Servers[0]
    shown_at = []
    original = server.bridge.broadcast

    def broadcast(message, prefix):
        original(message, prefix)
        shown_at.append((clock.current, server.shown[-1]))

    server.bridge.broadcast = broadcast
    monkeypatch.setattr(actionperformer, 'datetime', clock)
    monkeypatch.setattr(actionperformer, 'asyncio', SimpleNamespace(
        sleep=clock.sleep,
        to_thread=asyncio.to_thread,
        get_running_loop=asyncio.get_running_loop,
    ))
    config = {'snap_minutes': [0, 30], 'countdown_minutes': [30, 10, 5, 1], 'watch_interval': 300, **config}
    performer = ActionPerformer(server, router, SimpleNamespace(**config))
    restarted_at = []

    async def restartNow():
        restarted_at.append(clock.current)

    performer.restartNow = restartNow
    asyncio.run(performer.scheduleRestart(minutes))
    return shown_at, restarted_at[0]


def testCountdownIsAccurateAndReadsCorrectly(monkeypatch, router):
    start = datetime(2026, 12, 22, 14, 14, 23, 400000, tzinfo=ZoneInfo('America/Chicago'))

    shown_at, restarted_at = schedule(monkeypatch, router, start, 60)

    assert restarted_at - datetime(2026, 12, 22, 15, 30, tzinfo=router.tz) < timedelta(seconds=0.1)
    assert [message for _, message in shown_at] == [
        '[Oxide] The server will restart at 03:30 PM CST.',
        '[Oxide] Restart in 30 minutes!',
        '[Oxide] Restart in 10 minutes!',
        '[Oxide] Restart in 5 minutes!',
        '[Oxide] Restart in 1 minute!',
        *(f'[Oxide] Restarting in {n} seconds!' for n in range(10, 1, -1)),
        '[Oxide] Restarting in 1 second!',
    ]
    for when, message in shown_at[1:]:
        amount = int(re.search(r'in (\d+)', message)[1]) * (60 if 'minute' in message else 1)
        assert abs((restarted_at - when).total_seconds() - amount) < 0.1, message


def testCountdownSkipsMarksThatHaveAlreadyPassed(monkeypatch, router):
    start = datetime(2026, 7, 1, 15, 0, 50, tzinfo=ZoneInfo('America/Chicago'))

    shown_at, _ = schedule(monkeypatch, router, start, 1)

    messages = [message for _, message in shown_at]
    assert messages[0] == '[Oxide] The server will restart at 03:30 PM CDT.'
    assert messages[1] == '[Oxide] Restart in 10 minutes!'


def testBroadcastWithoutItsOwnPrefixStillNamesOxide(router):
    router.broadcast(router.messages.scheduled_restart_cancelled)

    assert router.router.Servers[0].shown == [
        '[Oxide] Scheduled restart cancelled because the server recovered.',
    ]


def testEveryPlaceholderInTheMessagesGuideWorks(router):
    guide = '\n'.join(line for line in GUIDE.read_text(encoding='utf-8').splitlines() if line.startswith('#'))
    placeholders = {
        text
        for text in re.findall(r'\{\{\w+\}\}|\$\([\w.]+\([^()]*\)\)', guide)
        if text != '{{field}}' and 'field' not in text and 'value, ...' not in text
    }
    assert {'{{server_name}}', '{{bridge_url}}', '$(math.round(threshold_ram, 2))'} <= placeholders

    for placeholder in placeholders:
        router.broadcast(placeholder, **CALLER_VALUES)

    assert not [text for text in router.router.Servers[0].shown if '{{' in text or '$(' in text]


def testFunctionsReadServerAndProfileValues(router):
    router.broadcast('{{prefix}} $(strings.upper(oxide_id)) $(math.round(threshold_ram, 2)) $(min(weight_ram, 1))')

    assert router.router.Servers[0].shown == ['[Oxide] SMP 6.00 1']


def testServerPlaceholdersWorkInRestartReasons(monkeypatch):
    monkeypatch.setattr(settings.messages, 'reason_ram', '$(upper(server_name)) ({{server_domain}}:{{server_port}}): {{value}}')
    server = settings.servers[0]
    instance = OxideServerInstance(server, None)

    result = instance.evaluator.evaluate({
        'ram_gib': 7,
        **dict.fromkeys((
            'cpu_percent', 'uptime_seconds', 'tps', 'tps_1m', 'tps_5m', 'tps_15m', 'mspt',
            'loaded_chunks', 'loaded_entities', 'gc_stats', 'thread_stats',
        )),
    })

    assert result['reasons'] == [f'{server.display_name.upper()} ({server.server_ip}:{server.server_port}): 7']
