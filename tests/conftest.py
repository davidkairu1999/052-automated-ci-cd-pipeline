from delivery.core import ROOT, owned


def pytest_sessionstart():
    owned(ROOT / ".scratch").mkdir(exist_ok=True)
