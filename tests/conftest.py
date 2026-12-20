from pathlib import Path

import pytest

from incidentops.db import Store
from incidentops.schemas import IncidentInput


@pytest.fixture
def store(tmp_path):
    database = Store('sqlite:///' + str(tmp_path / 'test.sqlite3'))
    yield database
    database.engine.dispose()


@pytest.fixture
def incident():
    return IncidentInput.model_validate_json(Path('fixtures/bad-deployment.json').read_text())
