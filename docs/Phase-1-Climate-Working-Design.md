# Phase 1 — Climate: working design and investigation checkpoint

**Project:** Place Probe  
**Checkpoint:** 2026-12-22  
**Status:** Partial design; temperature candidate selected provisionally, precipitation/snowfall and extreme-event research pending. No production implementation or provider contract is implied.  
**Foundation:** [Phase 0 — Geographic Discovery and Population Geography](Phase-0-Geographic-Discovery-Design.md), including Appendix B (elevation priming).

## Start here when resuming

**Next test: Scottish precipitation.** Use the existing `test_rainshadow.py` (CHELSA annual precipitation bio12 raster for 1981–2010) with Dunstaffnage, Braemar and Nairn coordinates below. Compare the results to Met Office station monthly precipitation, aggregated over the same years with missing/estimated observations explicitly counted. Then compare ERA5 precipitation if useful. Do not restart the temperature-provider investigation or introduce national fallback branches prematurely.

Remaining work, in order:

- [ ] Validate CHELSA precipitation in Scotland and other representative global terrain; establish monthly/annual units, coverage and historical access.
- [ ] Investigate actual snowfall, distinguishing fresh snow depth/accumulation, snowfall water equivalent and snow depth on ground; test station observations and global products at validation locations.
- [ ] Identify extreme weather variables: extreme heat/cold, heavy rain/flooding, drought, wildfire and other hazards; distinguish statistics derivable from daily data from hazards requiring distinct resources.
- [ ] Test practical bulk ERA5-Land access and a reproducible coast/terrain grid-selection and elevation correction procedure. Benchmark extraction, storage, refresh and restart behavior at representative scale.
- [ ] Verify the CHELSA daily catalog completeness and update policy; retain as alternative/validation resource, not an automatic per-location temperature substitute.
- [ ] Finalize fixed baseline, historical period, trend definitions, coverage/quality thresholds, statistical summaries, schema and production provider choices.
- [ ] Add exact license/attribution requirements for chosen releases to README; finalize the Phase 1 design document.

## 1. Agreed architecture

- Place Probe is a new project; no changes to Place Picker.
- Climate belongs to the **populated area**, referenced by individual towns. Walkability belongs to the town, using its verified OSM center. Use inhabited population cells and their weights/elevations rather than political boundary centroids or the commercial town center.
- Phase 0 supplies residential coordinates, cell population and Copernicus DEM elevation; keep the native source grid, source DEM provenance, representative elevation and aggregate population-weighted elevation statistics. See Phase 0 Appendix B.
- Prefer one worldwide primary temperature dataset and one coherent daily time series per location. Derive normals, distributions, extremes and trends from that series. Precipitation and snowfall may use distinct providers and methodology with explicit provenance.
- Avoid country-by-country data acquisition where reliable global products exist. A regional reference can validate estimates; a regional fallback is an explicit design choice, not a silent mixture. Keep provisional source results separate from published chosen results.
- Use a fixed historical baseline rather than continually moving it. The comparative tests use **1981–2010**; exact production reference period and trend years still require selection. For warming trends, consider separate trends from January lows and July highs (and comparable seasonal/monthly measures; test what each reveals). Support both hemispheres and all twelve months. Do not call a seasonal mean a monthly mean daily maximum/minimum.
- Preserve source availability and completeness: unknown is not zero or NaN in persisted facts; do not invent missing measurements. Show fully supported ranked results separately from potentially suitable places with incomplete data. For minimum-snowfall hard criteria, a valid observed partial-period lower bound meeting the minimum can qualify, marked incomplete; otherwise the missing total remains unknown unless known to fail. This is a planned later scoring behavior, not part of provider ingestion.
- Maintain valid previously published data pending successful validation of a new dataset release. Store actual fetch dates separately from scheduling/check-due dates; no fabricated dates. Refresh on new source/version/data availability, with independent per-provider lifecycle and staging/atomic publication.
- Retain monthly data for later UI/seasonality comparison, not just one annual score. Users can eventually choose hard filters versus weighted preferences; do not assume everyone prefers winter/summer or rural life.

## 2. Provider decisions (provisional where indicated)

| Variable | Preferred candidate | Decision/status |
| --- | --- | --- |
| Temperature time series | ERA5-Land, with validated local elevation/grid-selection correction | Preferred candidate, not final; Open-Meteo is a test access service, not proof of production bulk feasibility. |
| Monthly low/high averages, box-plot distributions, monthly extremes, warming | Derived consistently from that one daily series | Agreed; exact baseline, thresholds and aggregation retained as open design decisions. |
| Precipitation | CHELSA | Promising fine-resolution global data; still validate outside US. |
| Snowfall | Unselected | Research required; snow depth and water equivalent not interchangeable with fresh snow accumulation. |
| Other extreme events | Unselected | Research and define metrics before selecting sources. |
| PRISM, NOAA, Met Office | Regional gridded or station references | Use for regression validation and comparison, not automatic primary/fallback choices. |

ERA5-Land native grid is approximately 9 km; CHELSA is 30 arcseconds (about 1 km north-south). CHELSA provides terrain-aware downscaling; its temperature climatologies and daily products were accessible in tests. Their common reliance on reanalysis means comparisons between models are not independent validation.

The corrected temperature experiments used **Open-Meteo's** land grid-cell selection and statistical elevation correction. Providing a target elevation fixed some coastal NoData and substantially improved Skagway and Braemar estimates. This is not functionality that native ERA5-Land files automatically supply. A production implementation must reproduce or otherwise validate cell selection, elevation adjustment and coast handling. Corrected average temperatures do not guarantee correct day-to-day distributions or inversions, maritime influences, lake effects or other local conditions. A single additive elevation correction cannot solve rain-shadow precipitation.

Open-Meteo's historical API exposes precipitation from coarser ERA5 (about 25 km) rather than independently modeled fine-scale ERA5-Land precipitation; do not label those precipitation tests as native ERA5-Land. Inspect directly accessed products separately.

## 3. Experimental evidence — long-term temperature averages

Tests use station coordinates and 1981–2010 baseline, two values per entry: January mean daily minimum / July mean daily maximum (°F). This is a small diagnostic suite, not a representative global accuracy study. Station normal completeness, station relocation, exposure, day definition, and source training/validation overlap matter.

### Michigan Upper Peninsula: lake influence

| Site | NOAA | PRISM | CHELSA | ERA5-Land native |
| --- | --- | --- | --- | --- |
| Copper Harbor | 13.8 / 70.8 | 13.8 / 72.2 | 10.1 / 67.9 | 9.9 / 67.6 |
| Marquette | 12.5 / 74.5 | 11.8 / 74.3 | 11.0 / 73.7 | 8.4 / 74.5 |
| Munising | 11.3 / 74.1 | 11.4 / 74.8 | 11.8 / 72.1 | 11.3 / 71.9 |
| Newberry 1N | 5.1 / 76.0 | 6.6 / 77.4 | 7.1 / 77.5 | 6.6 / 75.7 |
| Marquette WSO AP | 5.2 / 76.4 | 6.8 / 77.3 | 8.7 / 73.1 | 7.3 / 74.0 |

PRISM fits these stations best, but they may be used as inputs to PRISM. CHELSA and ERA5-Land capture some spatial differences but have local biases. NOAA station observations include the actual local lake effects; nearest-station extrapolation may not.

### Scotland: coastal and mountain locations

| Site | Met Office | CHELSA | ERA5-Land native | Corrected ERA5-Land |
| --- | --- | --- | --- | --- |
| Dunstaffnage | 35.9 / 64.2 | 36.1 / 60.9 | NoData | 36.0 / 61.2 |
| Braemar | 29.3 / 64.4 | 28.7 / 60.9 | 26.9 / 58.4 | 30.2 / 61.7 |
| Nairn | 33.3 / 65.6 | 35.2 / 63.8 | NoData | 35.3 / 62.9 |

Met Office averages are calculated from available non-estimated January/July records (27–29 values per metric); exact coverage differs. Nairn and Braemar stations moved within the baseline. Both providers underestimate July maxima in these tests. Corrected ERA5-Land and CHELSA have comparable mean absolute errors (January 1.0 vs 0.9°F; July 2.8 vs 2.9°F).

### Skagway, Alaska: alpine coastal geometry

The former Place Picker Census center (59.464464, -135.275743) is on steep terrain and not reflective of the airport or town. Native ERA5-Land returned the same cell for station, airport and Census center (59.5, -135.3, 881 m elevation), with January low 7.1°F and July high 52.7°F. With target airport elevation 7.4 m, the corrected result was 17.3°F / 62.9°F. CHELSA airport 15.5°F / 67.2°F; Census center 10.5°F / 59.3°F. NOAA historical airport 1981–2010 normal reported 21.3°F / 64.2°F, but the airport has a shorter underlying record and historic coordinates differ; interpret cautiously. Correct residential location plus accurate elevation is material.

## 4. Daily temperature test — July 2010

Both models returned 31/31 days of lows and highs for all four locations (248 temperature values each). CHELSA sampled 62 COG daily rasters in 138.0 seconds. Corrected Open-Meteo ERA5-Land required four point time-series API requests (hourly temps summarized into 06:00–06:00 UTC days) in 3.6 seconds. These are observed experiment timings, **not** a global throughput estimate; spatial-batch raster reads and point-by-point API access scale differently.

| Site | Station mean low/high °F | CHELSA mean low/high °F | Corrected ERA5-Land mean low/high °F |
| --- | --- | --- | --- |
| Dunstaffnage | 53.2 / 63.0 | 52.8 / 59.7 | 52.6 / 59.8 |
| Braemar | 48.0 / 62.6 | 48.6 / 59.1 | 49.7 / 59.7 |
| Nairn | 51.1 / 65.5 (estimated) | 53.3 / 62.7 | 52.8 / 62.1 |
| Skagway airport | 51.1 / 60.1 | 52.7 / 62.7 | 50.5 / 58.4 |

Skagway NOAA downloadable CSV: station USW00025335, 31 valid Tmax and Tmin observations. The corrected ERA5-Land averages are closer to observed lows and highs than CHELSA in this month. Both exaggerate nighttime variability; CHELSA is closer for certain daytime extremes. Monthly averages alone are not sufficient validation of the daily distribution. Station observation-day windows may differ, and hourly sampling may not capture instantaneous extrema.

### Skagway distributions (°F)

| Metric/source | Min | 25th | Median | 75th | Max |
| --- | ---: | ---: | ---: | ---: | ---: |
| Daily low NOAA | 47.0 | 50.0 | 51.0 | 52.0 | 54.0 |
| Daily low CHELSA | 48.5 | 50.9 | 52.4 | 54.4 | 61.3 |
| Daily low corrected ERA5-Land | 45.6 | 47.7 | 50.1 | 53.3 | 56.8 |
| Daily high NOAA | 54.0 | 56.5 | 60.0 | 62.5 | 71.0 |
| Daily high CHELSA | 55.3 | 58.4 | 63.2 | 66.4 | 71.2 |
| Daily high corrected ERA5-Land | 49.2 | 53.2 | 58.0 | 63.0 | 69.4 |

Quartiles use linear interpolation (NumPy percentile or equivalent). Box plots can show the middle 50%, median and full dataset range (if using min/max whiskers, label them explicitly; these are not conventional 1.5-IQR whiskers).

## 5. Precipitation experiments — Cascades rain shadow (1981–2010)

Annual precipitation in inches, including rain and solid precipitation in liquid-water equivalent; this is not annual snowfall depth.

| Station | NOAA | PRISM | CHELSA | ERA5 (coarse) |
| --- | ---: | ---: | ---: | ---: |
| Snoqualmie Falls | 62.06 | 60.12 | 72.22 | 76.20 |
| Stampede Pass | 81.23 | 85.95 | 91.26 | 52.27 |
| Cle Elum | 22.27 | 26.11 | 30.32 | 37.65 |
| Ellensburg | 8.96 | 8.84 | 9.08 | 17.81 |
| Mean absolute error | — | 2.66 | 7.09 | 16.83 |

CHELSA captures the overall precipitation gradient and dry interior, but overestimates Cle Elum by 36%. PRISM overestimates Cle Elum by 17%; ERA5 misrepresents the increase at the crest and overestimates Ellensburg by nearly 100%. Correcting elevation for temperature does not fix this precipitation bias. Next validate CHELSA outside the CONUS using Scotland; confirm consistent precipitation semantics and the availability of monthly estimates.

## 6. Reproduction notes and source links

### Station coordinates (lat, lon; elevation m where used)

| Location | Coordinates | Elevation |
| --- | --- | --- |
| Skagway Airport | 59.45383, -135.32769 | 7.4 |
| Dunstaffnage | 56.451, -5.439 | 3 |
| Braemar (historical site used in tests) | 57.011, -3.396 | 339 |
| Nairn (site after 1998) | 57.593, -3.821 | 23 |
| Copper Harbor | 47.4667, -87.8833 | — |
| Marquette | 46.5458, -87.3794 | — |
| Munising | 46.4122, -86.6625 | — |
| Newberry 1N | 46.3725, -85.5089 | — |
| Marquette WSO AP | 46.5314, -87.5492 | — |
| Snoqualmie Falls | 47.5414, -121.8361 | — |
| Stampede Pass | 47.2767, -121.3372 | — |
| Cle Elum | 47.1889, -120.9131 | — |
| Ellensburg | 46.9692, -120.5400 | — |

Station records:
- [Met Office historical stations](https://www.metoffice.gov.uk/research/climate/maps-and-data/historic-station-data); [Dunstaffnage](https://www.metoffice.gov.uk/pub/data/weather/uk/climate/stationdata/dunstaffnagedata.txt), [Braemar](https://www.metoffice.gov.uk/pub/data/weather/uk/climate/stationdata/braemardata.txt), [Nairn](https://www.metoffice.gov.uk/pub/data/weather/uk/climate/stationdata/nairndata.txt). Monthly fields yyyy, mm, tmax/tmin °C, frost, rain mm, sun; `---` missing, `*` estimated. Use complete years for annual precipitation or explicitly mark incomplete years; do not merely average incomplete totals.
- [NOAA Skagway airport station](https://www.ncei.noaa.gov/cdo-web/datasets/GHCND/stations/GHCND%3AUSW00025335/detail), [July 2010 NOAA daily CSV download](https://www.ncei.noaa.gov/access/services/data/v1?dataset=daily-summaries&stations=USW00025335&startDate=2010-07-01&endDate=2010-07-31&dataTypes=TMAX,TMIN&units=standard&format=csv). Link downloads CSV directly. [NCEI data service docs](https://www.ncei.noaa.gov/support/access-data-service-api-user-documentation).
- [PRISM archived 1981–2010 800m normals](https://ftp.prism.oregonstate.edu/archive/normals/us/1981-2010/800m/). ZIP/BIL file naming `PRISM_{var}_30yr_normal_1981_2010_800m_{month}_bil.zip`; temperature °C, annual ppt month 14 in mm. Check metadata.

### CHELSA

- [Climatologies v2.1](https://www.chelsa-climate.org/datasets/chelsa_climatologies), example URL `https://os.zhdk.cloud.switch.ch/chelsav2/GLOBAL/climatologies/1981-2010/tasmin/CHELSA_tasmin_01_1981-2010_V.2.1.tif`.
- [CHELSA annual precipitation bio12 raster](https://os.zhdk.cloud.switch.ch/chelsav2/GLOBAL/climatologies/1981-2010/bio/CHELSA_bio12_1981-2010_V.2.1.tif). Bio12 units kg/m²/yr = mm water equivalent; tested scale 0.1, offset 0; mm / 25.4 gives inches.
- [Daily v2.1 dataset](https://www.chelsa-climate.org/datasets/chelsa_daily), [file browser](https://zhc-c.s3.cloud.switch.ch/chelsainput/chelsa-daily.html), [data publication DOI](https://doi.org/10.16904/envidat.687). Catalog lists 1941-01-01 to 2025-08-29, **active (incomplete)** at checkpoint; verify actual date inventory and latest releases.
- Tested daily URL pattern: `https://zhc-c.s3.cloud.switch.ch/chelsadaily{var}/chelsa/global/daily/{var}/{year}/CHELSA_{var}_{day:02d}_{month:02d}_{year}_V.2.1.tif` for tasmin, tasmax. Day precedes month; verified July 25 filename. Both extrema use a 06 UTC to next-day 06 UTC definition.
- Daily raster dimensions 43200 × 20880, uint16, scale 0.1, offset 0, NoData 65535, decoded Kelvin. Climatology temperature rasters tested use scale 0.1, offset -273.15 (decoded °C), and no NoData metadata; do not assume uniform encoding. Explicitly mask and verify.
- Rasterio remote sampling: `rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_USE_HEAD="NO")`; then `src.sample([(lon, lat)], masked=True)`. The daily host initially returned HTTP 408 on open; a GET Range bytes=0-1023 returned HTTP 206, and disabling HEAD resolved the issue. Do not download full rasters blindly; single Jan 1 file was ~151.5 MB compressed. Group by date/tile and sample many cells per read; validate actual scale/throughput. Use retry, version record and coverage accounting for failed reads.
- Existing local exploratory scripts: `test_chelsa.py`, `test_prism.py`, `test_rainshadow.py`, `test_chelsa_daily.py`, `test_chelsa_month.py`. They are prototypes, not assumed committed in the repo.

### ERA5-Land / Open-Meteo

- [Open-Meteo historical weather API documentation](https://open-meteo.com/en/docs/historical-weather-api), endpoint `https://archive-api.open-meteo.com/v1/archive`.
- Temperature experiment params: `models=era5_land`, lat/lon, target `elevation` in m, `cell_selection=land`, dates, `temperature_unit=fahrenheit`. For uncorrected test `elevation=nan`, `cell_selection=nearest`; setting only land with elevation=nan did not fix coastal NoData. Returned elevation after correction is the requested target, not native grid elevation; retain both separately.
- For 30-year normal use `daily=temperature_2m_min,temperature_2m_max` with known timezone and definition; January/July each have 930 days in 1981–2010.
- For July 2010 matched daily window use `hourly=temperature_2m`, `timezone=GMT`, dates 2010-07-01 through 2010-08-01 inclusive. Compute min/max of each 24-hour block starting 06:00 UTC. Exclude or flag incomplete blocks. Production should decide local-day vs aligned UTC convention and persist it; hourly extrema are estimates of actual extremes.
- Precipitation experiment `models=era5`, `daily=precipitation_sum`, `precipitation_unit=mm`, same time range; 10,957 days / 30 complete years, inches = total mm / 30 / 25.4.
- Handle 429 rate limiting and retries; free point API throughput unsuitable for assumed worldwide mass point ingestion without verifying terms, quotas and scaling. Investigate [Copernicus Climate Data Store ERA5-Land hourly](https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land) and cloud chunked/bulk formats. No assumption that built-in Open-Meteo corrections are present there.
- Existing local prototypes: `test_era.py`, `test_era_month.py` (hourly corrected test).

## 7. Proposed derived climate records (not final schema)

For each populated area/version and source variable record dataset/release, historical period, day definition, native and target coordinates/grid IDs/elevation, correction and sampling/aggregation method/version, population weight coverage, per-month number of valid observations/years, actual fetch/publish dates, confidence/availability and validation state.

Temperature daily series (at selected cells or reproducible aggregated area resolution) should support monthly statistics for both lows and highs: mean, minimum, Q1, median, Q3, maximum, useful extreme percentiles and exceedance counts. Define area daily aggregation before computing quantiles: a population-weighted mean across cells followed by an across-days quantile is not the same statistic as averaging cell quantiles or the hottest/coldest inhabited location. Consider preserving spatial variability separately. For long-lived storage, assess columnar time-series files (e.g., Parquet) plus SQL metadata/derived summaries, versus storing daily series in DB. Do not duplicate whole global source grids or commit to retaining every raw hourly value before sizing.

Also keep monthly precipitation/snowfall, annual totals, valid coverage, extremes definitions and trend metrics. Do not confuse min/max in a single observation period with climatological mean daily lows/highs. Decide how to represent January/July extremes in southern hemisphere as absolute calendar months rather than labeling them universally summer/winter.

## 8. Regression and quality plan

Keep Skagway, the Michigan lake/inland tests, the Cascades transect and the three Scottish stations as permanent test fixtures. Add broader global validation (including southern hemisphere, islands, high mountains, deserts, polar and tropical settings) before declaring production readiness. Preserve raw observations/revision where licensing permits and distinguish independent validation from station inputs used by models. Test day boundaries, leap days, no-data masks and genuine zero, Kelvin vs Celsius and scale/offset, Tmin ≤ Tmax, grid selection, correction, missing dates, lake/coast and terrain, population-weighted aggregation, repeated ingest, timeouts/rate limits, new-release refresh and atomic publication. For matched daily validation use aligned observation-day semantics when possible; assess bias, MAE and quantile/threshold accuracy, not just mean agreement.

## 9. Scope boundary and future phases

Climate first. Later work includes walkability, local facilities, socioeconomic data and other criteria. Tourism pressure is specifically deferred to **Phase 5**: visitor presence relative to resident population, peak months, duration and seasonality; arrivals, visitor-days, overnight stays and simultaneous presence are distinct measures. Preserve monthly facts so users can compare seasonal climate and tourism together. No global small-town tourism dataset has been selected; this does not block Phase 1.

## 10. Acknowledgment and unresolved decisions

The above source links identify test data; they are not a substitute for reviewing the exact selected production product license, citation, attribution and use terms. CHELSA V2.1 data page reports CC0; cite the relevant data publication and model. Copernicus Climate Change Service and DEM products have their own required acknowledgments. Check Open-Meteo usage terms separately from source data permissions. Do not add preliminary providers to README as if already used in production.

The outstanding decision is not which dataset had the single closest result in one town, but which reliable and reproducible global approach supports the intended statistics at sustainable cost. Corrected ERA5-Land is the current leading temperature candidate; precipitation, snowfall and extreme-event research and final implementation/storage design remain open.
