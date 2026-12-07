from dataclasses import dataclass, fields
import re
from copy import deepcopy
from collections.abc import Mapping

from mapres import datamap, syntax


@datamap.braces.config(recursive=True)
class EvaluationConfig:
    __user_config_path__ = 'config/evaluation.yaml'
    __default_config_path__ = 'defaultconfigs/evaluation.yaml'

    profiles: list = 'profiles'


@dataclass
class EvaluationProfile:
    __syntax__ = syntax.braces

    id: str = 'default'

    sample_duration: float | int = 5.0
    sample_interval: float | int = 1.0
    sample_outlier_drop: int = 1

    threshold_ram: float = 6.0
    threshold_cpu: float = 150.0
    threshold_uptime: float = 12.0
    threshold_min_uptime: float = 30.0
    threshold_tps: float = 19.5
    threshold_tps_1m: float = 19.5
    threshold_tps_5m: float = 19.5
    threshold_tps_15m: float = 19.5
    threshold_mspt: float = 50.0
    threshold_loaded_chunks: int = 0
    threshold_loaded_entities: int = 0
    threshold_gc_pause_ms: float = 200.0
    threshold_thread_peak: int = 500

    weight_ram: int = 2
    weight_cpu: int = 2
    weight_uptime: int = 1
    weight_tps: int = 3
    weight_tps_1m: int = 1
    weight_tps_5m: int = 1
    weight_tps_15m: int = 1
    weight_mspt: int = 3
    weight_loaded_chunks: int = 0
    weight_loaded_entities: int = 0
    weight_gc_pause_ms: int = 2
    weight_thread_peak: int = 2

    restart_wait_seconds: int = 30
    restart_timeout: int = 120
    restart_online_interval: int = 2
    restart_unhealthy_evaluations: int = 2
    restart_recovery_evaluations: int = 2

    threshold_low_gap: int = 2
    low_gap_minutes: int = 120
    high_gap_minutes: int = 60
    player_neutral_limit: int = 5
    player_medium_limit: int = 15
    player_low_delay_minutes: int = 30
    player_medium_delay_minutes: int = 60
    player_high_delay_minutes: int = 120
    snap_minutes: list = None
    watch_interval: int = 300

    def as_map(self):
        return {field.name: getattr(self, field.name) for field in fields(self) if field.init}


class fallbacks:
    profiles = []


# Backward-compatible Python export name for existing integrations.
EvaluatorConfig = EvaluationConfig


_PROFILE_FIELDS = {
    'sampling': {
        'duration': ('sample_duration', (int, float)),
        'interval': ('sample_interval', (int, float)),
        'drop_outliers': ('sample_outlier_drop', int),
    },
    'thresholds': {
        'ram': ('threshold_ram', (int, float)),
        'cpu': ('threshold_cpu', (int, float)),
        'uptime': ('threshold_uptime', (int, float)),
        'min_uptime': ('threshold_min_uptime', (int, float)),
        'tps': ('threshold_tps', (int, float)),
        'tps_1m': ('threshold_tps_1m', (int, float)),
        'tps_5m': ('threshold_tps_5m', (int, float)),
        'tps_15m': ('threshold_tps_15m', (int, float)),
        'mspt': ('threshold_mspt', (int, float)),
        'loaded_chunks': ('threshold_loaded_chunks', int),
        'loaded_entities': ('threshold_loaded_entities', int),
        'gc_pause_ms': ('threshold_gc_pause_ms', (int, float)),
        'thread_peak': ('threshold_thread_peak', int),
    },
    'weights': {
        'ram': ('weight_ram', int),
        'cpu': ('weight_cpu', int),
        'uptime': ('weight_uptime', int),
        'tps': ('weight_tps', int),
        'tps_1m': ('weight_tps_1m', int),
        'tps_5m': ('weight_tps_5m', int),
        'tps_15m': ('weight_tps_15m', int),
        'mspt': ('weight_mspt', int),
        'loaded_chunks': ('weight_loaded_chunks', int),
        'loaded_entities': ('weight_loaded_entities', int),
        'gc_pause_ms': ('weight_gc_pause_ms', int),
        'thread_peak': ('weight_thread_peak', int),
    },
    'restart': {
        'wait_seconds': ('restart_wait_seconds', int),
        'timeout': ('restart_timeout', int),
        'online_interval': ('restart_online_interval', int),
    },
    'schedule': {
        'threshold_low_gap': ('threshold_low_gap', int),
        'low_gap_minutes': ('low_gap_minutes', int),
        'high_gap_minutes': ('high_gap_minutes', int),
        'player_neutral_limit': ('player_neutral_limit', int),
        'player_medium_limit': ('player_medium_limit', int),
        'player_low_delay_minutes': ('player_low_delay_minutes', int),
        'player_medium_delay_minutes': ('player_medium_delay_minutes', int),
        'player_high_delay_minutes': ('player_high_delay_minutes', int),
        'snap_minutes': ('snap_minutes', list),
    },
}

_OPTIONAL_PROFILE_FIELDS = {
    'restart': {
        'unhealthy_evaluations': ('restart_unhealthy_evaluations', int),
        'recovery_evaluations': ('restart_recovery_evaluations', int),
    },
    'schedule': {
        'player_neutral_limit': ('player_neutral_limit', int),
        'player_medium_limit': ('player_medium_limit', int),
        'player_low_delay_minutes': ('player_low_delay_minutes', int),
        'player_medium_delay_minutes': ('player_medium_delay_minutes', int),
        'player_high_delay_minutes': ('player_high_delay_minutes', int),
    },
}

_LEGACY_PROFILE_FIELDS = {
    'thresholds': {'players'},
    'weights': {'players'},
}

_ALLOWED_PROFILE_KEYS = set(_PROFILE_FIELDS) | {'watch_interval', 'extends'}


def _deep_merge(base, override):
    merged = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = deepcopy(value)
    return merged


def _validate_and_convert(profile_id, raw):
    if not re.fullmatch(r'[a-z0-9_-]{1,32}', profile_id):
        raise ValueError(f'evaluation profile ID {profile_id!r} is invalid')

    unknown = set(raw) - _ALLOWED_PROFILE_KEYS
    if unknown:
        raise ValueError(f'evaluation profile {profile_id!r} has unknown keys: {", ".join(sorted(unknown))}')

    for section, allowed in _PROFILE_FIELDS.items():
        if section not in raw:
            continue
        if not isinstance(raw[section], Mapping):
            raise ValueError(f'evaluation profile {profile_id!r}.{section} must be a mapping')
        optional_fields = _OPTIONAL_PROFILE_FIELDS.get(section, {})
        legacy_fields = _LEGACY_PROFILE_FIELDS.get(section, set())
        unknown_fields = set(raw[section]) - (set(allowed) | set(optional_fields) | legacy_fields)
        if unknown_fields:
            raise ValueError(
                f'evaluation profile {profile_id!r}.{section} has unknown keys: '
                f'{", ".join(sorted(unknown_fields))}'
            )

    values = {'id': profile_id}
    for section, fields_map in _PROFILE_FIELDS.items():
        section_data = raw.get(section, {})
        optional_fields = _OPTIONAL_PROFILE_FIELDS.get(section, {})
        for yaml_name, (attribute, types) in {**fields_map, **optional_fields}.items():
            if yaml_name not in section_data:
                continue
            value = section_data[yaml_name]
            if isinstance(value, bool) or not isinstance(value, types):
                raise ValueError(
                    f'evaluation profile {profile_id!r}.{section}.{yaml_name} has an invalid value'
                )
            if attribute in {'restart_unhealthy_evaluations', 'restart_recovery_evaluations'} and value < 1:
                raise ValueError(
                    f'evaluation profile {profile_id!r}.{section}.{yaml_name} must be at least 1'
                )
            if attribute.startswith('weight_') and value < 0:
                raise ValueError(
                    f'evaluation profile {profile_id!r}.{section}.{yaml_name} must be non-negative'
                )
            if isinstance(value, list):
                if not all(isinstance(item, int) and not isinstance(item, bool) for item in value):
                    raise ValueError(
                        f'evaluation profile {profile_id!r}.{section}.{yaml_name} must contain integers'
                    )
            values[attribute] = value

    missing = []
    for section, fields_map in _PROFILE_FIELDS.items():
        section_data = raw.get(section)
        if not isinstance(section_data, Mapping):
            missing.append(section)
            continue
        for yaml_name in fields_map:
            if yaml_name not in section_data:
                missing.append(f'{section}.{yaml_name}')
    if 'watch_interval' not in raw:
        missing.append('watch_interval')
    if missing:
        raise ValueError(
            f'evaluation profile {profile_id!r} is incomplete; missing: {", ".join(missing)}'
        )

    if 'watch_interval' in raw:
        value = raw['watch_interval']
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f'evaluation profile {profile_id!r}.watch_interval has an invalid value')
        values['watch_interval'] = value

    profile = EvaluationProfile(**values)

    if profile.player_neutral_limit < 0:
        raise ValueError(f'evaluation profile {profile_id!r}.schedule.player_neutral_limit must be non-negative')
    if profile.player_medium_limit <= profile.player_neutral_limit:
        raise ValueError(
            f'evaluation profile {profile_id!r}.schedule.player_medium_limit must be greater than '
            'player_neutral_limit'
        )
    for attribute in (
        'player_low_delay_minutes',
        'player_medium_delay_minutes',
        'player_high_delay_minutes',
    ):
        if getattr(profile, attribute) < 0:
            raise ValueError(
                f'evaluation profile {profile_id!r}.schedule.{attribute} must be non-negative'
            )

    if not (
        profile.player_low_delay_minutes
        <= profile.player_medium_delay_minutes
        <= profile.player_high_delay_minutes
    ):
        raise ValueError(
            f'evaluation profile {profile_id!r}.schedule player delays must increase '
            'from low to medium to high'
        )

    required = set(fields(profile)) - {'id', 'snap_minutes'}
    missing = []
    for field in fields(profile):
        if field.name in {'id', 'snap_minutes'}:
            continue
        value = getattr(profile, field.name)
        if value is None:
            missing.append(field.name)
    if missing:
        raise ValueError(f'evaluation profile {profile_id!r} is incomplete')
    return profile


def resolve_evaluation_profiles(entries):
    if not isinstance(entries, list) or not entries:
        raise ValueError('evaluation.yaml must contain a non-empty profiles list')

    raw_profiles = {}
    for index, entry in enumerate(entries):
        if not isinstance(entry, Mapping):
            raise ValueError(f'evaluation.yaml profiles[{index}] must be a mapping')
        profile_id = entry.get('id')
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ValueError(f'evaluation.yaml profiles[{index}] must have a non-empty id')
        profile_id = profile_id.strip()
        if profile_id in raw_profiles:
            raise ValueError(f'evaluation profile ID is duplicated: {profile_id}')
        raw_profiles[profile_id] = dict(entry)

    if 'default' not in raw_profiles:
        raise ValueError('evaluation.yaml must contain a profile named default')

    resolved_raw = {}

    def resolve(profile_id, stack=()):
        if profile_id in resolved_raw:
            return resolved_raw[profile_id]
        if profile_id in stack:
            raise ValueError(f'evaluation profile inheritance cycle: {profile_id}')

        raw = deepcopy(raw_profiles[profile_id])
        base_id = raw.pop('extends', None)
        raw.pop('id', None)
        if base_id is not None:
            if not isinstance(base_id, str) or base_id not in raw_profiles:
                raise ValueError(f'evaluation profile {profile_id!r} extends unknown profile {base_id!r}')
            effective = _deep_merge(resolve(base_id, (*stack, profile_id)), raw)
        else:
            effective = raw

        resolved_raw[profile_id] = effective
        return effective

    for profile_id in raw_profiles:
        resolve(profile_id)

    profiles = {}
    for profile_id, raw in resolved_raw.items():
        profiles[profile_id] = _validate_and_convert(profile_id, raw)
    return profiles
