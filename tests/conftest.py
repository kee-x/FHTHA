import pytest

from evaluation.fixtures import make_database


@pytest.fixture
def database(tmp_path,monkeypatch):
    path=tmp_path/'fixture.duckdb'
    make_database(path)
    monkeypatch.setenv('CLAIMS_DB',str(path))
    return path
