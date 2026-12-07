import os
import shutil
from pathlib import Path

_profile_test_config = Path('/tmp/oxide-profile-tests')
shutil.rmtree(_profile_test_config, ignore_errors=True)
_profile_test_config.mkdir(parents=True, exist_ok=True)
os.environ.setdefault('OXIDE_CONFIG_DIR', str(_profile_test_config))

from oxide.configclasses.evaluation import resolve_evaluation_profiles


def complete_profile(profile_id='default'):
    return {
        'id': profile_id,
        'sampling': {'duration': 5.0, 'interval': 1.0, 'drop_outliers': 1},
        'thresholds': {
            'ram': 6.0,
            'cpu': 150.0,
            'uptime': 12.0,
            'min_uptime': 30.0,
            'tps': 19.5,
            'tps_1m': 19.5,
            'tps_5m': 19.5,
            'tps_15m': 19.5,
            'mspt': 50.0,
            'loaded_chunks': 0,
            'loaded_entities': 0,
            'gc_pause_ms': 200.0,
            'thread_peak': 500,
        },
        'weights': {
            'ram': 2,
            'cpu': 2,
            'uptime': 1,
            'tps': 3,
            'tps_1m': 1,
            'tps_5m': 1,
            'tps_15m': 1,
            'mspt': 3,
            'loaded_chunks': 0,
            'loaded_entities': 0,
            'gc_pause_ms': 2,
            'thread_peak': 2,
        },
        'restart': {'wait_seconds': 30, 'timeout': 120, 'online_interval': 2},
        'schedule': {
            'threshold_low_gap': 2,
            'low_gap_minutes': 120,
            'high_gap_minutes': 60,
            'player_neutral_limit': 5,
            'player_medium_limit': 15,
            'player_low_delay_minutes': 30,
            'player_medium_delay_minutes': 60,
            'player_high_delay_minutes': 120,
            'snap_minutes': [0, 30],
        },
        'watch_interval': 300,
    }


def testProfileInheritanceOverridesOnlyNamedValues():
    profiles = resolve_evaluation_profiles([
        complete_profile(),
        {
            'id': 'conservative',
            'extends': 'default',
            'restart': {'wait_seconds': 60},
            'schedule': {'low_gap_minutes': 180},
        },
    ])

    assert profiles['default'].restart_wait_seconds == 30
    assert profiles['conservative'].restart_wait_seconds == 60
    assert profiles['conservative'].low_gap_minutes == 180
    assert profiles['conservative'].threshold_ram == 6.0


def testRestartConfirmationSettingsDefaultAndCanBeOverridden():
    profiles = resolve_evaluation_profiles([
        complete_profile(),
        {
            'id': 'conservative',
            'extends': 'default',
            'restart': {
                'unhealthy_evaluations': 3,
                'recovery_evaluations': 4,
            },
        },
    ])

    assert profiles['default'].restart_unhealthy_evaluations == 2
    assert profiles['default'].restart_recovery_evaluations == 2
    assert profiles['conservative'].restart_unhealthy_evaluations == 3
    assert profiles['conservative'].restart_recovery_evaluations == 4


def testRestartConfirmationSettingsMustBePositive():
    profile = complete_profile()
    profile['restart']['unhealthy_evaluations'] = 0

    try:
        resolve_evaluation_profiles([profile])
    except ValueError as exc:
        assert 'must be at least 1' in str(exc)
    else:
        raise AssertionError('Zero restart confirmation checks should fail')


def testWeightsCannotBeNegative():
    profile = complete_profile()
    profile['weights']['loaded_chunks'] = -1

    try:
        resolve_evaluation_profiles([profile])
    except ValueError as exc:
        assert 'must be non-negative' in str(exc)
    else:
        raise AssertionError('Negative evaluation weights should fail')


def testMissingDefaultProfileFails():
    try:
        resolve_evaluation_profiles([complete_profile('conservative')])
    except ValueError as exc:
        assert 'profile named default' in str(exc)
    else:
        raise AssertionError('Missing default profile should fail')


def testInheritanceCycleFails():
    profiles = [
        complete_profile(),
        {'id': 'one', 'extends': 'two'},
        {'id': 'two', 'extends': 'one'},
    ]
    try:
        resolve_evaluation_profiles(profiles)
    except ValueError as exc:
        assert 'inheritance cycle' in str(exc)
    else:
        raise AssertionError('Inheritance cycle should fail')


def testEvaluatorReasonUsesCallableMathRound():
    from mapres import datamap

    from oxide.evaluator import Evaluator

    @datamap.braces
    class TestMessages:
        reason_ram: str = 'RAM: {{round(value, 1)}} exceeded its threshold of {{round(threshold, 1)}} GiB'

    profile = complete_profile()
    resolved_profiles = resolve_evaluation_profiles([profile])
    evaluator_profile = resolved_profiles['default']
    messages = TestMessages()
    evaluator = Evaluator(evaluator_profile, messages)

    result = evaluator.evaluate({
        'ram_gib': 6.26,
        'cpu_percent': 10.0,
        'uptime_seconds': 3600,
        'players': 0,
        'tps': 20.0,
        'tps_1m': 20.0,
        'tps_5m': 20.0,
        'tps_15m': 20.0,
        'mspt': 10.0,
        'loaded_chunks': None,
        'loaded_entities': None,
        'gc_stats': None,
        'thread_stats': None,
    })

    assert result['reasons'] == ['RAM: 6.3 exceeded its threshold of 6.0 GiB']
