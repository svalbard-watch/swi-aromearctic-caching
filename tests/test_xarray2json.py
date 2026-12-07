"""Xarray2Json: the leaflet-velocity JSON and the Cloud Optimized GeoTIFFs the frontend reads."""

import gzip
import json
import os

import numpy as np
import pandas as pd
import pytest
import rasterio
import rioxarray.raster_array
import xarray as xr

from src.xarray2json import xarray2json
from src.xarray2json.xarray2json import Xarray2Json

VELOCITY = (
    "leaflet_velocity_eastward_wind_10m_northward_wind_10m_2026-12-07T010000Z.json.gz"
)


@pytest.fixture
def x2j(processed):
    return Xarray2Json(path=processed)


def read_velocity(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


# --- leaflet-velocity ----------------------------------------------------------------------


def test_velocity_file_has_one_u_and_one_v_record_on_the_grid(x2j, tmp_path):
    x2j.generate_json_leaflet_velocity(
        "eastward_wind_10m", "northward_wind_10m", str(tmp_path), time=1
    )

    assert sorted(os.listdir(tmp_path)) == [VELOCITY]  # no temp file left behind
    assert oct(os.stat(tmp_path / VELOCITY).st_mode & 0o777) == "0o644"
    u, v = read_velocity(tmp_path / VELOCITY)
    lon, lat = x2j.ds.longitude.values, x2j.ds.latitude.values
    for record, number, name in (
        (u, 2, "eastward_wind_10m"),
        (v, 3, "northward_wind_10m"),
    ):
        h = record["header"]
        assert (h["parameterNumber"], h["parameterNumberName"]) == (number, name)
        assert h["refTime"] == "2026-12-07T01:00:00Z"
        assert h["centerName"] == "Norwegian Meteorological Institute"
        assert (h["nx"], h["ny"]) == (lon.size, lat.size)
        assert h["lo1"] == pytest.approx(lon.min()) and h["lo2"] == pytest.approx(
            lon.max()
        )
        assert h["la1"] == pytest.approx(lat.max()) and h["la2"] == pytest.approx(
            lat.min()
        )
        assert h["dx"] > 0 and h["dy"] > 0
        assert len(record["data"]) == lon.size * lat.size
    speed = np.hypot(np.array(u["data"], dtype=float), np.array(v["data"], dtype=float))
    assert np.nanmax(np.abs(speed - 5.0)) <= 0.15  # values are rounded to 0.1


def test_velocity_file_goes_to_the_working_directory_by_default(
    x2j, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    x2j.generate_json_leaflet_velocity(
        "eastward_wind_10m", "northward_wind_10m", time=1
    )
    assert os.listdir(tmp_path) == [VELOCITY]


@pytest.mark.parametrize(
    "attrs, center",
    [({"publisher_institution": "MET Norway"}, "MET Norway"), ({}, "Unknown")],
)
def test_velocity_center_name_falls_back(tmp_path, attrs, center):
    ds = xr.Dataset(
        {
            name: (("time", "latitude", "longitude"), np.ones((1, 2, 3)))
            for name in ("u", "v")
        },
        coords={
            "time": pd.to_datetime(["2026-12-07T00:00"]),
            "latitude": [79.0, 78.0],
            "longitude": [10.0, 11.0, 12.0],
        },
        attrs=attrs,
    )
    ds.to_netcdf(tmp_path / "in.nc")
    out = tmp_path / "out"
    out.mkdir()
    Xarray2Json(str(tmp_path / "in.nc")).generate_json_leaflet_velocity(
        "u", "v", str(out)
    )
    (name,) = os.listdir(out)
    u, _ = read_velocity(out / name)
    assert u["header"]["centerName"] == center
    assert (u["header"]["dx"], u["header"]["dy"]) == (1.0, 1.0)


@pytest.mark.parametrize("remove_temp_first", [False, True])
def test_velocity_failure_leaves_no_file(x2j, tmp_path, monkeypatch, remove_temp_first):
    def broken_dump(obj, f):
        if remove_temp_first:
            os.remove(f.name)
        raise OSError("disk full")

    monkeypatch.setattr(xarray2json.json, "dump", broken_dump)
    with pytest.raises(OSError, match="disk full"):
        x2j.generate_json_leaflet_velocity(
            "eastward_wind_10m", "northward_wind_10m", str(tmp_path)
        )
    assert os.listdir(tmp_path) == []


def test_velocity_into_a_missing_folder_raises(x2j, tmp_path):
    with pytest.raises(FileNotFoundError):
        x2j.generate_json_leaflet_velocity(
            "eastward_wind_10m", "northward_wind_10m", str(tmp_path / "missing")
        )


# --- Cloud Optimized GeoTIFF ---------------------------------------------------------------

COG = "cog_air_temperature_2m_2026-12-07T020000Z.tif"


def test_cog_is_web_mercator_with_the_converted_values(x2j, tmp_path):
    x2j.generate_geojson_grided(
        "air_temperature_2m", str(tmp_path), time=2, conversion_fct=lambda k: k - 273.15
    )

    assert os.listdir(tmp_path) == [COG]
    assert oct(os.stat(tmp_path / COG).st_mode & 0o777) == "0o644"
    with rasterio.open(tmp_path / COG) as src:
        assert src.crs.to_epsg() == 3857
        assert src.dtypes == ("float32",)
        assert src.profile["compress"].lower() == "deflate"
        assert src.profile["tiled"]
        band = src.read(1, masked=True)
        assert band.count() > 0
        assert np.allclose(band.compressed(), 270.0 - 273.15, atol=1e-3)
        left, bottom, right, top = src.bounds
        # Svalbard (~10-30E, 76-80N) is inside the raster, in metres
        assert left < 1.2e6 and right > 3.3e6 and bottom < 1.3e7 and top > 1.37e7


def test_cog_without_conversion_goes_to_the_working_directory(
    x2j, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    x2j.generate_geojson_grided("surface_air_pressure")
    (name,) = os.listdir(tmp_path)
    assert name == "cog_surface_air_pressure_2026-12-07T000000Z.tif"
    with rasterio.open(tmp_path / name) as src:
        assert np.allclose(src.read(1, masked=True).compressed(), 100000.0)


@pytest.mark.parametrize("remove_temp_first", [False, True])
def test_cog_failure_leaves_no_file(x2j, tmp_path, monkeypatch, remove_temp_first):
    def broken_to_raster(self, path, **kwargs):
        if remove_temp_first:
            os.remove(path)
        raise OSError("disk full")

    monkeypatch.setattr(
        rioxarray.raster_array.RasterArray, "to_raster", broken_to_raster
    )
    with pytest.raises(OSError, match="disk full"):
        x2j.generate_geojson_grided("air_temperature_2m", str(tmp_path))
    assert os.listdir(tmp_path) == []


@pytest.mark.xfail(
    strict=True,
    reason="bug: mkstemp is inside the try, so when it fails the cleanup reads the unbound "
    "temp_path and raises UnboundLocalError instead of the real FileNotFoundError",
)
def test_cog_into_a_missing_folder_raises_file_not_found(x2j, tmp_path):
    with pytest.raises(FileNotFoundError):
        x2j.generate_geojson_grided("air_temperature_2m", str(tmp_path / "missing"))
