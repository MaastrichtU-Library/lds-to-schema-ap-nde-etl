from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from lds2apnde.config import Config, parse_config
from lds2apnde.load import SourceGraph, load

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
EXAMPLE_CONFIG = ROOT / "config.example.yaml"
API = "https://digitalcollections.library.maastrichtuniversity.nl/api/"
DATASET_URI = "https://n2t.net/ark:/27364/dset1"


@pytest.fixture
def config_data() -> dict:
    """The example config as a dict, with a test dataset URI."""
    data = yaml.safe_load(EXAMPLE_CONFIG.read_text(encoding="utf-8"))
    data["dataset_uri"] = DATASET_URI
    return data


@pytest.fixture
def config(config_data) -> Config:
    return parse_config(config_data)


@pytest.fixture
def config_file(tmp_path, config_data) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config_data, sort_keys=False), encoding="utf-8")
    return path


@pytest.fixture(scope="session")
def source() -> SourceGraph:
    return load(FIXTURES / "sample.ttl")
