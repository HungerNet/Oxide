from types import SimpleNamespace

from calagoapi import Panel
from calagoapi.servers import Server

from oxide.metricfetcher import MetricFetcher


GIB = 1024 ** 3


class FakeServersApi:
    def __init__(self, samples):
        self.samples = iter(samples)

    def resources(self, server_id):
        sample = next(self.samples)
        if isinstance(sample, Exception):
            raise sample
        ram, cpu = sample
        return {'memory_bytes': ram * GIB, 'cpu_absolute': cpu}


class UnavailableBridge:
    def __getattr__(self, name):
        return lambda: None


def make_fetcher(samples):
    # A real CalagoAPI server, so its resource cache behaves as it does in production.
    panel = Panel(url='https://panel.example.test', api_key='key')
    panel.api.servers = FakeServersApi(samples)
    server = Server(panel, 'server-id', 'SMP')
    server.bridge = UnavailableBridge()
    return MetricFetcher(server)


def testEverySnapshotReadsCurrentResources():
    fetcher = make_fetcher([(1, 100.0), (4, 250.0)])

    first = fetcher.snapshot()
    second = fetcher.snapshot()

    assert (first['ram_gib'], first['cpu_percent']) == (1, 100.0)
    assert (second['ram_gib'], second['cpu_percent']) == (4, 250.0)


def testFailedRefreshDoesNotReportStaleResources():
    fetcher = make_fetcher([(1, 100.0), ConnectionError('panel down')])

    fetcher.snapshot()
    failed = fetcher.snapshot()

    assert failed['ram_gib'] is None
    assert failed['cpu_percent'] is None


def testOutlierDropAlwaysKeepsASample():
    assert make_fetcher([(2, 50.0)]).snapshot(drop_outliers=1)['ram_gib'] == 2


def testOutlierDropRemovesHighestAndLowestSamples(monkeypatch):
    clock = iter([0, 0, 1, 2, 3])
    monkeypatch.setattr('oxide.metricfetcher.time', SimpleNamespace(
        time=lambda: next(clock),
        sleep=lambda seconds: None,
    ))
    fetcher = make_fetcher([(1, 10.0), (2, 20.0), (30, 900.0)])

    snapshot = fetcher.snapshot(duration=3, interval=1, drop_outliers=1)

    assert (snapshot['ram_gib'], snapshot['cpu_percent']) == (2, 20.0)
