"""main(): one velocity file and seven COGs per forecast hour, from the downloaded file."""

import os

import numpy as np
import pytest
import rasterio
from loguru import logger

import main


@pytest.fixture
def run(tmp_path, monkeypatch, processed):
    """Run main() in tmp_path, on the processed fixture instead of THREDDS, for 2 hours."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(main, "HOURS_TO_PROCESS", 2)
    calls = []

    def download(**kwargs):
        calls.append(kwargs)
        return processed

    monkeypatch.setattr(main, "download_latest_near_surface_field_data", download)

    return calls


@pytest.fixture
def logs():
    lines = []
    handler = logger.add(lines.append, level="INFO")
    yield lines
    logger.remove(handler)


def test_main_writes_every_product_for_every_hour(run, tmp_path, logs):
    main.main()

    assert run == [{"time_steps": 2}]
    velocity = sorted(os.listdir(tmp_path / main.PATH_VELOCITY))
    assert velocity == [
        f"leaflet_velocity_eastward_wind_10m_northward_wind_10m_2026-12-07T0{h}0000Z.json.gz"
        for h in (0, 1)
    ]
    cogs = sorted(os.listdir(tmp_path / main.PATH_COG))
    assert len(cogs) == 2 * len(main.COG_VARIABLES) == 14
    assert {c.rsplit("_", 1)[0] for c in cogs} == {
        f"cog_{v['variable']}" for v in main.COG_VARIABLES
    }

    def values(name):
        with rasterio.open(tmp_path / main.PATH_COG / name) as src:
            return src.read(1, masked=True).compressed()

    assert np.allclose(
        values("cog_air_temperature_2m_2026-12-07T010000Z.tif"), -3.15, atol=1e-3
    )
    assert np.allclose(
        values("cog_surface_air_pressure_2026-12-07T010000Z.tif"), 1000.0
    )
    assert np.allclose(values("cog_relative_humidity_2m_2026-12-07T010000Z.tif"), 0.8)
    assert "Processing completed successfully" in "".join(logs)
    # No log file: the root filesystem can be read-only, and the console has the same lines.
    assert os.listdir(tmp_path) == [main.PATH_COG.strip("./").split("/")[0]]


def test_main_logs_and_reraises_a_failed_download(run, tmp_path, monkeypatch, logs):
    def offline(**kwargs):
        raise ConnectionError("thredds.met.no unreachable")

    monkeypatch.setattr(main, "download_latest_near_surface_field_data", offline)
    with pytest.raises(ConnectionError):
        main.main()
    assert "An error occurred: thredds.met.no unreachable" in "".join(logs)
    assert os.listdir(tmp_path / main.PATH_COG) == []


@pytest.fixture
def pings(monkeypatch):
    sent = []
    monkeypatch.setattr(main, "ping_monitoring", lambda: sent.append(True))
    return sent


def test_a_successful_run_sends_one_heartbeat(run, pings):
    main.main()
    assert pings == [True]


def test_a_failed_run_sends_no_heartbeat(run, pings, monkeypatch):
    def offline(**kwargs):
        raise ConnectionError("thredds.met.no unreachable")

    monkeypatch.setattr(main, "download_latest_near_surface_field_data", offline)
    with pytest.raises(ConnectionError):
        main.main()
    assert pings == []
