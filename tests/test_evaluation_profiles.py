import os
import shutil
from pathlib import Path
from ruamel.yaml import YAML

_profile_test_config = Path('/tmp/oxide-profile-tests')
shutil.rmtree(_profile_test_config, ignore_errors=True)
_profile_test_config.mkdir(parents=True, exist_ok=True)
os.environ.setdefault('OXIDE_CONFIG_DIR', str(_profile_test_config))

from oxide.configclasses.evaluation import resolve_evaluation_profiles


def complete_profile(profile_id='default'):
    return {
        'id': profile_id,
        'monitoring': {'check_interval': 300},
        'sampling': {'window': 5.0, 'interval': 1.0, 'outlier_drop': 1},
        'metric_thresholds': {
            'ram': 6.0,
            'cpu': 150.0,
            'uptime_hours': 12.0,
            'tps': 19.5,
            'tps_1m': 19.5,
            'tps_5m': 19.5,
            'tps_15m': 19.5,
            'mspt': 50.0,
            'chunks': 0,
            'entities': 0,
            'gc_pause': 200.0,
            'thread_peak': 500,
        },
        'score_weights': {
            'ram': 2,
            'cpu': 2,
            'uptime': 1,
            'tps': 3,
            'tps_1m': 1,
            'tps_5m': 1,
            'tps_15m': 1,
            'mspt': 3,
            'chunks': 0,
            'entities': 0,
            'gc_pause': 2,
            'thread_peak': 2,
        },
        'restart': {
            'min_server_uptime': 30.0,
            'wait': 30,
            'timeout': 120,
            'online_check_interval': 2,
        },
        'schedule': {
            'score_delay_cutoff': 2,
            'low_score_delay': 120,
            'high_score_delay': 60,
            'low_players_max': 5,
            'mid_players_max': 15,
            'low_players_delay': 30,
            'mid_players_delay': 60,
            'high_players_delay': 120,
            'restart_marks': [0, 30],
            'countdown_minutes': [30, 10, 5, 1],
        },
    }


def testProfileInheritanceOverridesOnlyNamedValues():
    profiles = resolve_evaluation_profiles([
        complete_profile(),
        {
            'id': 'conservative',
            'extends': 'default',
            'restart': {'wait': 60},
            'schedule': {'low_score_delay': 180},
        },
    ])

    assert profiles['default'].restart_wait_seconds == 30
    assert profiles['conservative'].restart_wait_seconds == 60
    assert profiles['conservative'].low_gap_minutes == 180
    assert profiles['conservative'].threshold_ram == 6.0


def testBundledProfilesKeepAllTuningAndSeparateCountdownFromClockMarks():
    profile_file = Path(__file__).parents[1] / 'src' / 'oxide' / 'defaultconfigs' / 'profiles.yaml'
    raw_profiles = YAML().load(profile_file.read_text(encoding='utf-8'))['profiles']

    profile = resolve_evaluation_profiles(raw_profiles)['default']

    assert profile.threshold_loaded_chunks == 300
    assert profile.threshold_loaded_entities == 500
    assert profile.weight_loaded_chunks == 1
    assert profile.weight_loaded_entities == 1
    assert profile.snap_minutes == [0, 30]
    assert profile.countdown_minutes == [30, 10, 5, 1]


def testRestartClockMarksAndCountdownAnnouncementsCanBeConfiguredSeparately():
    profile = complete_profile()
    profile['schedule']['restart_marks'] = [0, 15, 30, 45]
    profile['schedule']['countdown_minutes'] = [20, 10, 3]

    resolved = resolve_evaluation_profiles([profile])['default']

    assert resolved.snap_minutes == [0, 15, 30, 45]
    assert resolved.countdown_minutes == [20, 10, 3]


def testMinuteMarkListsRejectOutOfRangeValues():
    profile = complete_profile()
    profile['schedule']['restart_marks'] = [60]

    try:
        resolve_evaluation_profiles([profile])
    except ValueError as exc:
        assert 'between 0 and 59' in str(exc)
    else:
        raise AssertionError('Minute marks above 59 should fail')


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
    profile['score_weights']['chunks'] = -1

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
