import os
import subprocess
import sys

import pytest

from oxide.settings import ConfigurationError, SettingsManager


def load(monkeypatch, path, **files):
    for name, text in files.items():
        (path / f'{name}.yaml').write_text(text)
    monkeypatch.setenv('OXIDE_CONFIG_DIR', str(path))
    settings = SettingsManager()
    settings.load()
    return settings


def testDefaultsAreValid(monkeypatch, tmp_path):
    settings = load(monkeypatch, tmp_path)

    assert settings.logging.timezone == 'America/Chicago'
    assert [server.oxide_id for server in settings.servers] == ['smp', 'creative']


@pytest.mark.parametrize('timezone', ["''", 'Nowhere/City', 'America', '../UTC', '~'])
def testWrongTimezoneIsAConfigurationError(monkeypatch, tmp_path, timezone):
    with pytest.raises(ConfigurationError, match='timezone'):
        load(monkeypatch, tmp_path, logging=f'timezone: {timezone}\n')


@pytest.mark.parametrize('name, text, message', [
    ('config', 'servers: [', 'config'),
    ('config', 'servers: []\n', 'non-empty servers list'),
    ('config', 'servers:\n- oxide-id: Not Valid\n', 'oxide-id'),
    ('config', 'servers: 5\n', 'servers'),
    ('config', 'just text\n', 'config'),
    ('profiles', 'profiles: []\n', 'profiles'),
    ('logging', 'debug: maybe\n', 'debug'),
])
def testMistakesAreConfigurationErrors(monkeypatch, tmp_path, name, text, message):
    with pytest.raises(ConfigurationError, match=message):
        load(monkeypatch, tmp_path, **{name: text})


def testInvalidConfigurationStopsOxideWithoutATraceback(tmp_path):
    (tmp_path / 'config.yaml').write_text('servers: []\n')

    result = subprocess.run(
        [sys.executable, '-m', 'oxide'],
        env={**os.environ, 'OXIDE_CONFIG_DIR': str(tmp_path)},
        capture_output=True, text=True, timeout=30,
    )

    assert result.returncode == 1
    assert 'non-empty servers list' in result.stderr
    assert 'Traceback' not in result.stderr
