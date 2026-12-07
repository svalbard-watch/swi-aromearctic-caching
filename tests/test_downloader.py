"""The AROME-Arctic download and processing, on a local synthetic model file."""

import numpy as np
import pytest
import xarray as xr

from src.aa import downloader


@pytest.fixture
def out(processed):
    with xr.open_dataset(processed) as ds:
        yield ds.load()


def test_output_is_a_regular_lat_lon_grid_over_svalbard(out):
    assert set(out.dims) == {"time", "latitude", "longitude"}
    assert out.sizes["time"] == 3
    assert 7 <= float(out.longitude.min()) and float(out.longitude.max()) <= 35
    assert 74 <= float(out.latitude.min()) and float(out.latitude.max()) <= 81
    assert float(out.latitude[0]) > float(
        out.latitude[-1]
    )  # north first, as for a raster


def test_wind_is_rotated_to_east_north_and_keeps_its_speed(out):
    assert "x_wind_10m" not in out and "y_wind_10m" not in out
    speed = out["wind_speed_10m"].values
    assert np.nanmax(np.abs(speed - 5.0)) < 1e-3  # |(3, 4)| on every point
    east, north = out["eastward_wind_10m"].values, out["northward_wind_10m"].values
    assert np.nanmax(np.abs(np.hypot(east, north) - 5.0)) < 1e-3
    # grid-relative winds become earth-relative: the rotation varies across the grid
    assert np.nanstd(out["wind_direction_10m"].values) > 1.0
    direction = (np.rad2deg(np.arctan2(-east, -north)) + 360) % 360
    assert np.nanmax(np.abs(direction - out["wind_direction_10m"].values)) < 1e-3


def test_accumulated_precipitation_becomes_hourly(out):
    assert "precipitation_amount_acc" not in out
    hourly = out["precipitation_amount"]
    assert float(hourly.isel(time=1).mean()) == pytest.approx(1.0)
    assert float(hourly.isel(time=2).mean()) == pytest.approx(2.0)
    assert hourly.attrs["long_name"] == "precipitation_amount"


@pytest.mark.xfail(
    strict=True,
    reason="bug: the first step is divided by start_h (0 by default), so the first hour of "
    "precipitation is NaN (0/0) instead of the accumulated value",
)
def test_first_hour_of_precipitation_is_a_number(out):
    assert np.isfinite(out["precipitation_amount"].isel(time=0).values).any()


def test_potential_temperature_at_1000_hpa_equals_temperature(out):
    theta = out["air_potential_temperature_2m"].values
    assert np.nanmax(np.abs(theta - 270.0)) < 1e-3


def test_missing_static_fields_are_downloaded_first(tmp_path, arome_file, monkeypatch):
    real_open = xr.open_dataset
    opened = []

    def open_dataset(path, *args, **kwargs):
        opened.append(path)
        return real_open(
            arome_file if str(path).startswith("https://") else path, *args, **kwargs
        )

    monkeypatch.setattr(downloader.xr, "open_dataset", open_dataset)
    out = downloader.download_latest_near_surface_field_data(
        filename=arome_file,
        static_path=str(tmp_path / "statics"),
        time_steps=2,
        output=str(tmp_path / "temp" / "aa.nc"),
    )

    static = tmp_path / "statics" / "AA_static_fields_2p5km.nc"
    assert static.exists()
    assert opened[0].startswith(
        "https://thredds.met.no/thredds/dodsC/aromearcticarchive/"
    )
    with xr.open_dataset(static) as ds:
        assert {"projection_lambert", "land_area_fraction"} <= set(ds.variables)
        assert "time" not in ds.dims
    with xr.open_dataset(out) as ds:
        assert ds.sizes["time"] == 2


def test_static_download_returns_the_absolute_path(tmp_path, arome_file, monkeypatch):
    real_open = xr.open_dataset
    monkeypatch.setattr(
        downloader.xr, "open_dataset", lambda path, *a, **k: real_open(arome_file)
    )
    monkeypatch.chdir(tmp_path)
    path = downloader.download_MET_model_static_fields(out_path="statics/")
    assert path == str(tmp_path / "statics" / "AA_static_fields_2p5km.nc")


def test_custom_limits_crop_the_output(tmp_path, arome_file, statics):
    out = downloader.download_latest_near_surface_field_data(
        filename=arome_file,
        static_path=statics,
        lon_lims=[12, 28],
        lat_lims=[76, 80],
        time_steps=2,
        output=str(tmp_path / "aa.nc"),
    )
    with xr.open_dataset(out) as ds:
        assert 12 <= float(ds.longitude.min()) and float(ds.longitude.max()) <= 28
        assert 76 <= float(ds.latitude.min()) and float(ds.latitude.max()) <= 80
        assert ds.sizes["time"] == 2
