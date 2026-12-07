"""A small AROME-Arctic-like dataset on the model's Lambert grid, written to NetCDF.

It stands in for the THREDDS "latest" file and the static fields: same variable names,
same projection attributes, three hourly steps, a coarse grid over Svalbard.
"""

import numpy as np
import pandas as pd
import pyproj
import pytest
import xarray as xr

PROJ4 = "+proj=lcc +lat_0=77.5 +lon_0=-25 +lat_1=77.5 +lat_2=77.5 +no_defs +R=6.371e+06"
TIMES = pd.date_range("2026-12-07T00:00", periods=3, freq="h")
PRECIP_ACC = [0.0, 1.0, 3.0]  # accumulated since the start of the run


def arome_dataset():
    to_lcc = pyproj.Transformer.from_crs("EPSG:4326", PROJ4, always_xy=True)
    to_ll = pyproj.Transformer.from_crs(PROJ4, "EPSG:4326", always_xy=True)
    # A box of model grid points that covers 6-36E, 73-82N around Svalbard
    corners = [to_lcc.transform(lon, lat) for lon in (5, 37) for lat in (72.5, 82.5)]
    xs = np.arange(min(c[0] for c in corners), max(c[0] for c in corners), 40000.0)
    ys = np.arange(min(c[1] for c in corners), max(c[1] for c in corners), 40000.0)
    gx, gy = np.meshgrid(xs, ys)
    lon, lat = to_ll.transform(gx, gy)

    shape = (len(TIMES), len(ys), len(xs))

    def field(value):
        return (("time", "y", "x"), np.full(shape, value, dtype="float32"))

    precip = np.stack([np.full(shape[1:], v, dtype="float32") for v in PRECIP_ACC])
    return xr.Dataset(
        {
            "air_temperature_2m": field(270.0),
            "relative_humidity_2m": field(0.8),
            "x_wind_10m": field(3.0),
            "y_wind_10m": field(4.0),
            "surface_air_pressure": field(100000.0),
            "cloud_area_fraction": field(0.5),
            "precipitation_amount_acc": (
                ("time", "y", "x"),
                precip,
                {"long_name": "Accumulated precipitation_amount"},
            ),
            "surface_geopotential": field(0.0),
            "land_area_fraction": field(0.0),
            "projection_lambert": (
                (),
                0,
                {
                    "proj4": PROJ4,
                    "latitude_of_projection_origin": 77.5,
                    "longitude_of_central_meridian": -25.0,
                },
            ),
        },
        coords={
            "time": TIMES,
            "x": xs,
            "y": ys,
            "longitude": (("y", "x"), lon),
            "latitude": (("y", "x"), lat),
        },
        attrs={"institution": "Norwegian Meteorological Institute"},
    )


@pytest.fixture(scope="session")
def arome_file(tmp_path_factory):
    path = tmp_path_factory.mktemp("thredds") / "arome_arctic_det_2_5km_latest.nc"
    arome_dataset().to_netcdf(path)
    return str(path)


@pytest.fixture(scope="session")
def statics(tmp_path_factory, arome_file):
    """The static fields file as download_MET_model_static_fields writes it."""
    folder = tmp_path_factory.mktemp("statics")
    with xr.open_dataset(arome_file) as ds:
        ds.isel(time=0)[
            [
                "x",
                "y",
                "longitude",
                "latitude",
                "projection_lambert",
                "surface_geopotential",
                "land_area_fraction",
            ]
        ].to_netcdf(folder / "AA_static_fields_2p5km.nc")
    return str(folder)


@pytest.fixture(scope="session")
def processed(tmp_path_factory, arome_file, statics):
    """The reprojected file main() hands to Xarray2Json."""
    from src.aa.downloader import download_latest_near_surface_field_data

    out = tmp_path_factory.mktemp("temp") / "aa_latest.nc"
    return download_latest_near_surface_field_data(
        filename=arome_file, static_path=statics, time_steps=3, output=str(out)
    )
