# SWI Arome Arctic Caching

## Overview
This service prepares Arome Arctic data for use in the frontend.

## Folder Structure
The `/swi/data` directory should be mapped to the generic observation/weather volume. The expected structure is as follows:

| Path | Description |
|------|-------------|
| `/swi/data/forecast/aa/velocity` | Contains `grib2json`-ready files used by **Leaflet Velocity**. |
| `/swi/data/forecast/aa/cog` | Contains GeoTIFF files for static field variables. |

## Usage
To run the service, use the following Docker command:
```bash
docker run -v ./data:/swi/data ghcr.io/unis-svalbard-weather-information/swi-aromearctic-caching:latest
```
## Monitoring

Set `SWI_AAFORECAST_MONITORING_ENDPOINT` (optional) to a monitoring URL, an uptime check that
expects a ping every few hours. The job calls it once, with a GET, after a run that wrote every
product. A run that fails sends nothing, so the monitoring service raises the alert while the old
forecast stays online. A failed ping is logged and does not fail the job. The URL is not logged,
as it often holds a token.
