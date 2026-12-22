import asyncio
import os
import shutil
from datetime import timezone
from pathlib import Path
from types import SimpleNamespace

_test_config = Path('/tmp/oxide-restart-policy-tests')
shutil.rmtree(_test_config, ignore_errors=True)
_test_config.mkdir(parents=True, exist_ok=True)
os.environ.setdefault('OXIDE_CONFIG_DIR', str(_test_config))

from oxide.actionperformer import ActionPerformer
from oxide.app import OxideServerInstance
from oxide.configclasses.evaluation import EvaluationProfile
from oxide.configclasses.messages import MessagesConfig
from oxide.evaluator import Evaluator


def sample_metrics(**overrides):
    metrics = {
        'ram_gib': 1,
        'cpu_percent': 10,
        'uptime_seconds': 3600,
        'players': 0,
        'tps': 20,
        'tps_1m': 20,
        'tps_5m': 20,
        'tps_15m': 20,
        'mspt': 10,
        'loaded_chunks': {'total': 75},
        'loaded_entities': {'total': 245},
        'gc_stats': None,
        'thread_stats': None,
    }
    metrics.update(overrides)
    return metrics


def testZeroWeightMetricsDoNotProduceFlags():
    evaluator = Evaluator(EvaluationProfile(), MessagesConfig())

    result = evaluator.evaluate(sample_metrics())

    assert result['score'] == 0
    assert result['reasons'] == []


def testUptimeWeightStartsAtConfiguredHourThreshold():
    messages = MessagesConfig()
    messages.reason_uptime = 'Uptime: $(round(value, 1, True)) hours >= $(round(threshold, 1, True)) hours'
    evaluator = Evaluator(EvaluationProfile(), messages)

    below = evaluator.evaluate(sample_metrics(uptime_seconds=12 * 60 * 60 - 1))
    at_threshold = evaluator.evaluate(sample_metrics(uptime_seconds=12 * 60 * 60))

    assert below['score'] == 0
    assert below['reasons'] == []
    assert at_threshold['score'] == 1
    assert at_threshold['reasons'][0].startswith('Uptime:')
    assert '>=' in at_threshold['reasons'][0]


def testUnavailableMetricsAreNotTreatedAsUnhealthy():
    evaluator = Evaluator(EvaluationProfile(), MessagesConfig())

    result = evaluator.evaluate(sample_metrics(tps=-1, tps_1m=-1, tps_5m=-1, tps_15m=-1, mspt=-1))

    assert result['score'] == 0
    assert result['reasons'] == []


def testBreachedTpsWindowsContributeOnlyTheirHighestWeight():
    evaluator = Evaluator(EvaluationProfile(), MessagesConfig())
    metrics = sample_metrics(tps=19, tps_1m=19, tps_5m=19, tps_15m=19)

    result = evaluator.evaluate(metrics)

    assert result['score'] == 3
    assert len(result['reasons']) == 4


def testPlayerCountsChooseConfigurableScheduledDelay():
    instance = OxideServerInstance.__new__(OxideServerInstance)
    instance.profile = SimpleNamespace(
        threshold_min_uptime=30,
        threshold_low_gap=2,
        low_gap_minutes=120,
        high_gap_minutes=60,
        player_neutral_limit=5,
        player_medium_limit=15,
        player_low_delay_minutes=30,
        player_medium_delay_minutes=60,
        player_high_delay_minutes=120,
    )
    result = {'score': 3}

    assert instance.decideAction(result, {'uptime_seconds': 3600, 'players': 0}) == ('restart_now', None)
    assert instance.decideAction(result, {'uptime_seconds': 3600, 'players': 5}) == ('schedule_restart', 60)
    assert instance.decideAction(result, {'uptime_seconds': 3600, 'players': 6}) == ('schedule_restart', 60)
    assert instance.decideAction(result, {'uptime_seconds': 3600, 'players': 15}) == ('schedule_restart', 60)
    assert instance.decideAction(result, {'uptime_seconds': 3600, 'players': 16}) == ('schedule_restart', 120)


def testRestartRequiresConsecutiveFailingEvaluations():
    instance = OxideServerInstance.__new__(OxideServerInstance)
    instance.profile = SimpleNamespace(restart_unhealthy_evaluations=2)
    instance.consecutive_failures = 0

    assert instance._has_sustained_failure({'score': 1}) is False
    assert instance._has_sustained_failure({'score': 1}) is True
    assert instance._has_sustained_failure({'score': 0}) is False
    assert instance.consecutive_failures == 0


def testRecoveredScheduledRestartIsCancelledBeforeRestart():
    async def run_test():
        class FakeServer:
            def __init__(self):
                self.restarted = False

            def restart(self):
                self.restarted = True

        class FakeRouter:
            tz = timezone.utc

            def __init__(self):
                self.messages = SimpleNamespace(
                    scheduled='scheduled',
                    broadcast_restart_at='broadcast',
                    scheduled_restart_cancelled='cancelled',
                )
                self.infos = []
                self.broadcasts = []

            def info(self, message, **context):
                self.infos.append(message)

            def broadcast(self, message, **context):
                self.broadcasts.append(message)

        class FakeWebhook:
            def __init__(self):
                self.events = []

            async def send(self, event, **payload):
                self.events.append((event, payload))

        server = FakeServer()
        router = FakeRouter()
        webhook = FakeWebhook()
        config = SimpleNamespace(snap_minutes=None, countdown_minutes=[], watch_interval=1)
        performer = ActionPerformer(server, router, config, webhook=webhook)
        checks = 0

        async def recovered():
            nonlocal checks
            checks += 1
            return True

        result = await performer.scheduleRestart(
            20 / 60,
            recovery_check=recovered,
            recovery_interval=1,
        )

        assert result is False
        assert checks == 1
        assert server.restarted is False
        assert router.infos[-1] == 'cancelled'
        assert router.broadcasts[-1] == 'cancelled'
        assert [event for event, _ in webhook.events] == ['restartScheduled', 'restartCancelled']
        assert webhook.events[-1][1]['time'] == webhook.events[0][1]['time']

    asyncio.run(run_test())