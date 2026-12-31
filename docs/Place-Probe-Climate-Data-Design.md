# Place Probe — Climate Data Design and Decision Log

**Initial record:** 2026-12-26  
**Updated:** 2026-12-30 (Phase 1 climate change, Vancouver trend pilot, extremes and reusable source-data architecture)  
**Status:** Coordinate-first design piloted in nine US towns; PRISM selected as the initial CONUS temperature/precipitation provider. Bulk NOAA snowfall acquisition and climate-aware station selection piloted. Three 2020 station-year experiments support a modular snowfall architecture; no universal snow-phase/SLR formula or production model fallback is validated. Broader regional and independent validation remain open. Historical climate change is explicitly included in Phase 1; Vancouver ERA5/PRISM trends piloted. Future projections and daily-extreme validation remain open.  
**Companion:** [Phase 0 — Geographic Discovery and Population Geography](https://chatgpt.com/library?file_id=libfile_fde3_f-e8da63c6e3bc8191a9691f29136acbdc_403bcfb8a1a481918134c2ec81b3cbc9&account_id=personal)

This is a living design record for the new Place Probe project, not a change to the existing Place Picker application. It records decisions, proposed implementation approaches, experimental evidence and open questions. Keep source-specific processing in the snow research workbook as well; the workbook holds test results and adapter-level rules, while this document explains the architecture and why decisions were made.

## 1. Geographic contract — coordinates first

**Decision:** Place names are display labels, not climate lookup keys. A resolved populated area is the climate analysis target.

Phase 0 supplies project-owned geographic identities, OSM town-center coordinates, populated-area membership, residential population cells, population-weighted centers and versioned geographic snapshots. A named town center serves walkability and other town-specific analyses, but is not necessarily the best point for estimating residents' climate. Administrative boundaries can encompass mountains, water and uninhabited terrain.

- Accept a populated-area ID and geographic snapshot/version, WGS84 latitude/longitude, target elevation (with source/version), and, where warranted, the population distribution.
- Initially evaluate a representative point; preserve the option to sample multiple occupied cells or population-weighted subsets to represent variation within the settlement. Do not simply average an administrative polygon or substitute a ski-area forecast point for the town.
- Reuse a populated area's climate profile for associated towns when the geography, target definition and reference period match.
- Preserve the chosen sampling method, target point(s), elevation, coordinate reference system, and geography version in provenance.
- Convert WGS84 coordinates into each dataset's native CRS and longitude convention. Explicitly handle 0–360 longitude, antimeridian, land/water masks, raster NoData, grid-cell centers and resolution. Verify coordinate ordering for each API.
- Never query unresolved towns or silently fall back to an ambiguously matched place name.

## 2. Acquisition architecture

Two independent acquisition paths feed a common normalized climate layer:

1. **Gridded products:** Sample at the target coordinates (or approved representative cells). Retain actual grid-cell coordinates, resolution, model/grid elevation where available, dataset version, and whether interpolation or elevation adjustment was used.
2. **Station observations:** Use an internally maintained station registry to find suitable candidate stations, then retrieve observations by the provider's native station ID. Geographic search offered by a provider is a useful discovery shortcut, not the final station-selection authority.

Implement provider-specific adapters so API syntax, identifiers, field names, units, missing codes and time conventions never leak into geographic selection or ranking logic. A new country adds an adapter and inventory, not new geographic matching logic.

### Proposed station registry

Use normalized tables or equivalent data structures, with PostgreSQL/PostGIS spatial indexing as the proposed implementation:

| Entity | Key information |
| --- | --- |
| Station identity | Internal ID, provider, provider station ID, name, network, aliases, WMO/WIGOS/GHCN cross-references where verified |
| Station location history | Coordinates, elevation, CRS, validity interval, relocation and instrumentation metadata, station type |
| Station variable inventory | Station/sensor ID, native and canonical variable, units, method, period of availability, resolution, observation offset, quality convention |
| Dataset release and access | Version, license, attribution, source URL, inventory fetch timestamp, documentation and adapter version |
| Coverage audit | Variable, time period, expected/returned/valid days, flag counts, missing intervals, duplicates, measurement breaks |
| Geographic association | Target/area version, station/location version, distance, elevation difference, representativeness evidence, selection rationale and alternatives |

The same site can have multiple sensors, national station identifiers or historical successors. Do not merge records or splice stations solely because their names or coordinates match. Cross-network copies (e.g., ECCC and GHCN) are not independent measurements. Keep location validity distinct from data availability by variable. Inventory dates are candidate coverage, not proof of complete observations. Discover availability by provider, release, variable, time grain and actual object/date inventory rather than advertised dataset-wide dates; keep the inventory timestamp, missing intervals, and completeness audit. A 404 is unavailable, not zero precipitation. Cache successful point extracts by version, variable, date, coordinates/grid and sampling method; retain independently retryable failures and avoid repeated raster opens for multiple targets on the same date.

Refresh inventories incrementally; cache available metadata and fetched data, retain previous versions, and avoid downloading all observations worldwide before needed. Design for throttling, retries, restartable requests and idempotent writes.

## 3. Station selection and fallback

**Decision:** Select for climatic representativeness and quality, not simply geographic proximity. Selection may differ by variable and reference period.

- Query candidate stations using geodesic distance, initial configurable search radius and elevation difference. Consider valley/ridge position, coast and water proximity, exposure and intervening terrain, where reliable metadata exist.
- Check variable availability, actual daily coverage, quality flags, measurement method, relocation history, and compatibility with the desired period. Do not discard all candidates by an arbitrary small station-count cap before checking variable coverage.
- Prefer observed data for suitable targets; distinguish direct observations, observation-derived quantities, and model estimates. Where no suitable station exists, choose a validated regional or global grid/model with explicit provenance and lower confidence as appropriate; do not return a fabricated zero.
- Evaluate competing candidates, including valley stations rather than nearby high mountain sites. Revelstoke town and ski area illustrate why elevation and population location matter. Do not assume one station is best for every variable.
- Retain reason codes for rejection/selection, distance, elevation difference, coverage, and any transformations. Source choice and uncertainty must be explainable in the application.
- Keep observation quality (station flags, years and completeness) distinct from geographic representativeness (distance, terrain and climate similarity). A standard normal at an unsuitable site does not automatically outrank a provisional normal at a representative site. January PRISM climate screening improved held-out station agreement in the US pilot (section 15); this is not a production threshold calibration.
- Final scoring weights, distance limits, elevation tolerances, multi-station blending and completeness thresholds are open design/validation decisions, not production defaults established here.

## 4. Source access and geographic selection

| Source | Geographic access / station lookup | Candidate role |
| --- | --- | --- |
| CHELSA daily | Raster sampling at coordinates | Precipitation and snow-model inputs; temperature still requires comparative validation |
| ERA5 / ERA5-Land | Grid selection by lat/lon | Atmospheric variables, SWE and modeled snow comparison; observed snowfall discrepancies |
| PRISM | 30 arc-second normal raster sampling in native NAD83 CRS | Initial CONUS primary for temperature and total precipitation (section 14); daily and seasonal validation pending |
| Daymet | Point/grid | North American alternative; higher annual errors than PRISM on matched US stations; Canada and other coverage to validate |
| seNorge | NVE GTS API: WGS84 lon/lat -> EPSG:25833 UTM 33N x/y; sample 1 km cells | Promising regional modeled fresh snow and depth; national precipitation comparator; corrected precipitation candidate for physical snowfall estimation (section 13) |
| NOAA climate normals / GHCN-Daily | Station coordinate inventory, then native station ID | Station snowfall normals preferred when representative; quality- and coverage-audited daily records for derivation; benchmark for annual temperature and precipitation |
| ECCC Canada | Proximity search or local station inventory | Fresh snow and snow depth; known station gaps |
| DWD Germany | Station description inventory and historical station files | Observed snowfall candidate |
| MeteoSwiss | Station metadata CSV with coordinates/elevation; station ID | Observed snowfall candidate |
| GeoSphere Austria | Station ID for observations; lat_lon for gridded time series | Observed snowfall candidate |
| JMA Japan | Station metadata/IDs; historical tables | Observed and observation-derived snowfall; methodology break |
| MIDAS UK | Station metadata and IDs | Depth candidate; fresh snow field lacks data in sampled Scotland files |
| Frost Norway | Geometry/nearest query or local registry; station ID | Limited fresh snow inventory; snow depth/persistence |
| SMHI Sweden | Parameter-specific station inventory and station ID | Snow depth and ground coverage; fresh snow not found |
| FMI Finland | WFS bounding box or fmisid | Snow depth/persistence, weather model inputs |
| IMO Iceland | Station inventory and station ID | Observed precipitation phase and wet-bulb validation; depth |
| NGCD 26.09 | MET Norway THREDDS OPeNDAP; 1 km LAEA nearest-grid-cell | RR Type 2 + TG Type 1 for initial snowfall experiments in Finland, Sweden and Norway; no fresh snowfall or snow depth |

Geographic capability is documented or inferred from available inventories; not every spatial endpoint has been tested. Verify actual coverage, licenses and adapter behavior before approving any source for production.

Useful official documentation:
- [GHCN-Daily files](https://www.ncei.noaa.gov/pub/data/ghcn/daily/)
- [ECCC historical station search](https://climate.weather.gc.ca/historical_data/search_historic_data_e.html)
- [DWD historical daily station archive](https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/daily/kl/historical/)
- [MeteoSwiss download documentation](https://opendatadocs.meteoswiss.ch/general/download)
- [GeoSphere dataset types](https://dataset.api.hub.geosphere.at/v1/docs/user-guide/type.html)
- [JMA historical observations](https://www.data.jma.go.jp/stats/etrn/index.php)
- [Frost geometry and time conventions](https://frost.met.no/concepts2.html)
- [SMHI meteorological observations](https://opendata.smhi.se/metobs)
- [FMI WFS time series](https://en.ilmatieteenlaitos.fi/open-data-manual-time-series-data)
- [IMO weather API](https://api.vedur.is/weather/)

## 5. Canonical snow variables and scientific boundaries

Do not conflate fresh snowfall depth, snow water equivalent (SWE; liquid equivalent of accumulated or falling snow as specified), total snow depth on the ground, snow cover fraction, snowfall occurrence, and precipitation phase. Preserve physical units internally (e.g., mm liquid equivalent, cm depth, °C) and distinguish the observation type. Display inches and other user-preferred units only after canonical conversion.

Desired metrics: monthly/annual fresh snowfall, snowfall days, maximum snow depth, snow-cover days, longest continuous snow-covered period (proposed threshold >=1 cm), first/last snowfall and cover dates, SWE where applicable, and trends. Define thresholds and snow-year conventions explicitly; use appropriate seasons in both hemispheres. Preserve date identity and continuous snow seasons across calendar years.

- Initial comparison baseline: calendar years 1981–2010; later 1991–2020. Keep matching years when comparing sources. Do not treat an incomplete annual sum as a climate normal. Record years used and days valid.
- For persistence, distinguish missing from a true snow-free day; gaps cannot establish a continuous spell. A snow-cover fraction is not equal to a measured depth.
- Snow depth changes reflect settling, melt, sublimation and wind redistribution. Positive increments can miss snowfall during concurrent settling or miscount redistributed snow. They must not be relabeled as direct fresh snowfall.
- For modeled snowfall, validate two components separately: precipitation phase/fraction and fresh snow-to-liquid ratio (SLR). CHELSA precipitation and weather inputs are candidates. Use Iceland rain/sleet/snow observations to evaluate phase; those flags alone cannot establish phase fractions or snowfall amounts. Validate SLR against independent fresh snowfall and appropriate SWE observations; do not calibrate and test on the same events or assume that a fixed ratio solves biased precipitation.
- Preserve source measurement method and breaks, and avoid interpreting instrument changes as climate trends. Record observation windows and timezone; same date label does not guarantee co-temporal measurements.

## 6. Special processing log (also maintained in the snow research workbook)

| Source | Processing / caution |
| --- | --- |
| GHCN-Daily | Fixed-width station/month/element records; PRCP tenths of mm; SNOW and SNWD mm; missing sentinel -9999; retain measurement, quality and source flags; distinguish trace, zero and missing. |
| ECCC | TOTAL_SNOW and SNOW_ON_GROUND in cm in tested data; retain flags (including T, M); records returned are not valid values. Station successor may not measure same variable. |
| ERA5-Land | sf is snowfall water equivalent in m; determine accumulation convention and forecast resets before differencing. Small negative floating-point differences identified in tests; handle only validated numerical artifacts; investigate larger negatives. Snow depth/SWE variables are separate. |
| Open-Meteo ERA5 | snowfall reported in cm; confirm provider conversion/SLR before inferring SWE. Earlier tests divided by assumed 7:1; this is not a directly measured SWE value. Verify model, grid elevation and downscaling. |
| CHELSA | Raster scales/offsets from metadata; uint16 NoData 65535 in tested rasters; pr scale 0.1 (mm), tas/tasmin/tasmax scale 0.1 (K -> °C), hurs scale 0.001 (fraction), wind scale 0.01, pressure units must be confirmed before use. Transform WGS84 coordinates to raster CRS using always_xy=True even when the WKT has no exact EPSG code. Sample raster precisely; do not treat NoData as zero. Bias-corrected daily pr bucket has 1979–2019 year directories (checked 2026-12-26); January 2020 returned 404. Directory presence is not proof of all days. Do not silently substitute uncorrected prec for pr. |
| GeoSphere Austria | In tested shneu_manu fresh snow field, -1 means no snowfall; do not generalize across fields; check units and station metadata. |
| JMA Japan | In monthly tables, published annual snow total is Aug–Jul cold-season year, not calendar year. Sum Jan–Dec months for calendar comparison; -- represents no measurable amount (automatic observations can include trace/melted snowfall), 0 can represent trace, × missing, bracket/parenthesis quality marks require policy. 2005 method change at affected stations: positive hourly depth increments instead of older manual observations. Split/flag method regimes. |
| Frost Norway | over_time(thickness_of_snowfall_amount P1D) distinct from net snow-depth change. Daily PT6H offset; end-date query exclusive in tested request; query through next Jan 1 and filter target dates. Quality 0 validated; 1 may include corrections/interpolation; 2 not controlled. Preserve flags; do not silently fill seasonal gaps. Frost snow depth -1 indicates no snow in catalog, but confirm per variable. |
| seNorge Norway | rr total precipitation, rrl rain, rrsc snowfall liquid equivalent, fsw new snow water equivalent (mm), sdfsw fresh snowfall depth, sd snowpack depth (cm), swe snowpack water equivalent (mm). Daily 06 UTC end label. Honor NoDataValue and use returned start/time resolution, validate units and elevation. Daily phase partition uses a 0.5°C threshold; cannot resolve intra-day mixed phase. rr != rrl + rrsc in tested data; do not force reconciliation or apply inferred multipliers as corrections. |
| SMHI Sweden | Snow depth ID 8 daily and 52 minute; meters, -0.01 trace (<0.005 m), -0.02 patchy cover; ground condition code separate. Parameter-specific inventories. |
| FMI Finland | Daily WFS XML; use fmisid rather than accent-sensitive names; snow depth cm: -1 no snow, 0 no snow at station but nearby open areas have snow; rrday mm: -1 no precipitation, 0 trace (<0.1 mm), NaN missing. Multiple timestamps with NaN for unrelated variables; group by variable/time, retain valid observations, don't count these as duplicate days. Permanent cover definition longest period >=1 cm. |
| IMO Iceland | Daily SYNOP field r total precipitation 09–09, txx/tnn extremes 18–18, snd depth at 09, snc and sncm cover %. Day-average temperature may apply station/month correction for sparse observations. Rain/sleet/snow occurrence flags may coexist; preserve r_type code, raw values and nulls. tw observed daily wet-bulb is useful for validation, not necessarily event-weighted. |
| MIDAS UK | frsh_snw_amt correct intended variable, empty in sampled Scotland files despite available depth; QC version and station capability matter; do not infer fresh snowfall from depth. Await Met Office response. |

Relevant processing references: [JMA snow conventions](https://www.data.jma.go.jp/stats/data/mdrr/man/sampling.html); [Frost quality codes](https://frost.met.no/dataclarifications.html); [SMHI snow depth metadata](https://www.smhi.se/data/sok-oppna-data-i-utforskaren/se-acmf-meteorologiska-observationer-snodjup-dygnsvarde); [FMI snow statistics](https://en.ilmatieteenlaitos.fi/snow-statistics); [FMI observation FAQ](https://en.ilmatieteenlaitos.fi/download-observations-questions).

## 7. Evidence and outstanding work

- GHCN Revelstoke Airport Rd: 13 strictly complete years in 1981–2010, mean 150.84 in/year for those years, not a 30-year normal. 1995 station snow reporting stopped after March; recent station also sparse.
- JMA calendar-year 1981–2010 snowfall: Aomori 284.58 in (30 unflagged monthly years), Asahikawa 262.19 (30), Sapporo 196.23 (29), Kyoto 5.80 (30). These are monthly-total audits, not verified complete daily records. Earlier Open-Meteo ERA5 substantially underestimated Sapporo and Kyoto.
- Frost fresh snow inventory: 42 stations, none spanning 1981–2010, one spanning 1991–2020 (Tromsø SN90450). Checked 1991/2005/2020; seasonal gaps and quality codes prevent treating sums as complete. On 2020-10-30, 11.7 mm precipitation and 13 cm snow depth were recorded but fresh snow was missing, demonstrating risk of zero-filling.
- Earlier CHELSA December test: variable SLR estimate error +10.2% Stampede Pass (1984), −10.7% Flagstaff (1984), −35.5% Revelstoke (1990). Not sufficient to establish reliable global performance.
- FMI and SMHI public daily feeds have depth but no confirmed fresh snowfall amount. Iceland's metadata provides observed phase flags; historical coverage not yet tested. Germany, Switzerland, Austria, Japan, US and Canada are promising fresh snowfall sources, not all fully production-approved.
- Scotland: Met Office email sent 2026-12-24; await reply. Next archives to investigate include France, Italy, New Zealand. Continue source-by-source testing without delaying design progress.

## 8. Acceptance tests and update process

Before production selection: test coordinate order, known station matches, coastal/terrain mismatch, station transfers, leap days and exclusive boundaries, missing-vs-zero semantics, mixed phase, multiple sensors and duplicate records, incompatible observation windows, method breaks, same-year source comparisons, and missing whole seasons. Perform the planned 42-location precipitation and temperature comparisons; hold out locations/years from SLR calibration for independent evaluation.

For each new experiment, append to this decision log: date, question, dataset/version/endpoint, test location and period, result/completeness, decision, special processing, unresolved limitations, and link to scripts or spreadsheet evidence. Keep raw observations immutable; changes to derived outputs should be possible with updated adapter/model versions. Use the snow workbook's separate Special Processing sheet as the detailed implementation checklist. A dedicated [snow research workbook](https://chatgpt.com/library?file_id=libfile_fde3_f-c6bee7102b508191a3b0a10866f01254_403bcfb8a1a481918134c2ec81b3cbc9&account_id=personal) records source-specific processing, coverage and test results; update both records after validation.

## 9. Norway and CHELSA experiments — 2026-12-26

### Fresh snowfall and seasonal gaps
Frost SN90450 (Tromsø, 69.6537°N, 18.9368°E; 100 m; seNorge grid 99 m). All seNorge daily days available in the three sampled years. Frost sums are reported observations, not certified annual totals. Comparisons use matched day labels.

| Year | Frost days | Frost reported (in) | seNorge matched (in) | seNorge full year (in) | Gap-fill amount (in) | Matched bias |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1991 | 243/365 | 160.63 | 165.00 | 165.00 | 0.00 | +2.7% |
| 2005 | 273/365 | 146.06 | 127.01 | 127.01 | 0.00 | -13.0% |
| 2020 | 223/366 | 242.91 | 274.76 | 278.70 | 3.94 | +13.1% |

Of 357 missing fresh-snow days, model indicated zero on 355 and positive snow on two (2020-10-23: 0.8 cm; 2020-10-30: 9.2 cm). The latter had observed 11.7 mm precipitation and 13 cm snowpack depth. This supports seasonal reporting gaps, not a proven convention that blanks mean zero. Quality 0 only in 2020: 57 days, 27.17 in observed vs 22.91 modeled (-15.7%); 1991 and 2005 all code 2. Do not treat all numeric values as quality-controlled ground truth.

**Proposed hybrid:** use direct fresh snowfall in a defined local snow season where valid and representative; fill missing days with validated regional modeled snowfall if accepted, labeling each estimate (including estimated zero). Report explicit season months, the applicable season-year, observed/model-filled/unfilled counts and fractions, flags, source and version, and estimated contribution to totals. Retain raw values; never relabel a filled value as observed. A season may span calendar years; select season appropriate to local climate, not one universal October–April rule. Do not infer all omitted summer days are snow-free or treat a seasonal total as full annual snowfall. Model validation must consider Frost inputs/dependence, measurement windows, quality, multiple sites and holdout years. Confidence weights and coverage acceptance thresholds remain open.

### Snow depth and inhabited terrain
seNorge provides 1 km modeled snowpack depth and cover, maximum depth and potential continuous-cover metrics. Compare depth and snow-covered days separately; overall agreement can look high in snow-free climates. Frost depth gaps prevent validation at some station-years (e.g. Sjusjøen 2005); no fresh observations is not proof of zero. At Lillehammer-Sætherengen (240 m observed, 277 m grid), 1991 modeled 133 cover days vs 122 measured. At Sjusjøen-Storåsen (930 m station, 882 m grid), 1991 modeled 234 vs 205 measured, with 145.43 in modeled fresh snow; the city and upland are different climate targets. Multiple sites show both under- and overestimates; model is a candidate rather than production-certified.

### Total precipitation and phase partition
Annual totals, inches water equivalent (all numeric Frost observations, full day coverage):

| Site/year | Frost | seNorge rr | seNorge rrl + rrsc | rr bias | rrl + rrsc bias |
| --- | ---: | ---: | ---: | ---: | ---: |
| Tromsø 1991 | 41.35 | 49.37 | 63.32 | +19.4% | +53.1% |
| Tromsø 2005 | 50.85 | 57.20 | 74.91 | +12.5% | +47.3% |
| Tromsø 2020 | 52.57 | 65.47 | 82.71 | +24.6% | +57.3% |
| Bergen 2020 | 120.27 | 131.65 | 152.44 | +9.5% | +26.8% |

Rain-only event ratios rrl/rr ~1.37 at Tromsø across all three years, ~1.16 at Bergen. Cold/wet aggregate rrsc/rr ~1.14 at Tromsø, ~0.98 at Bergen (one cold/wet day). Separate model precipitation adjustments are documented; exact current location-specific factors remain unverified. Gauge undercatch and station/grid differences also matter. No mixed rain/snow days in 1,462 tested station-days. Daily snow model temperature threshold is documented at 0.5°C. Do not equate rain plus snowfall liquid equivalent with rr, or melt with precipitation; use separate variables and definitions. The comparatively good fresh snow result does not establish the accuracy of each underlying component.

### CHELSA vs. seNorge vs. Frost
January tests (inches water equivalent; each Frost/seNorge series 31 days):

| Site/year | Frost | seNorge rr | CHELSA pr | rr bias | CHELSA bias |
| --- | ---: | ---: | ---: | ---: | ---: |
| Tromsø 1991 | 6.35 | 7.97 | 9.88 | +25.4% | +55.5% |
| Tromsø 2005 | 4.39 | 5.91 | 6.97 | +34.5% | +58.7% |
| Tromsø 2020 | 6.20 | 8.13 | N/A | approx +31.1% | N/A |
| Bergen 2020 | 18.36 | 19.29 | N/A | approx +5.1% | N/A |

CHELSA pr 2020 had 0/31 valid days (404 for every file). Bucket ListObjectsV2 returned only 1979–2019 year directories; 1981–2010 directories exist but complete per-day coverage not established. 1991–2020 baseline not available from that bucket through 2020. Dataset-wide published dates do not guarantee variable availability. Monthly product is separate and should not be silently substituted for daily; verify aggregation and version. Keep 2020 in two-source validation; replace 2020 with 2010 for three-source annual tests (completed; see results below). seNorge rr is closer for the January and annual comparisons, but production source selection remains provisional. Frost/seNorge share daily 06 UTC ending date; CHELSA pr accumulation window still unverified. Compare monthly/annual totals as initial screening, not exact daily-event agreement.

### Completed three-source annual comparison (2026-12-26)

All four station-years have 365/365 common date labels (liquid-equivalent inches).

| Station/year | Frost | seNorge rr | CHELSA pr | seNorge bias | CHELSA bias |
| --- | ---: | ---: | ---: | ---: | ---: |
| Tromsø 1991 | 41.35 | 49.37 | 70.12 | +19.4% | +69.6% |
| Tromsø 2005 | 50.85 | 57.20 | 74.52 | +12.5% | +46.6% |
| Tromsø 2010 | 44.48 | 50.53 | 70.72 | +13.6% | +59.0% |
| Bergen 2010 | 63.94 | 77.13 | 78.17 | +20.6% | +22.3% |

Mean absolute annual percentage differences relative to Frost: 16.5% seNorge, 49.4% CHELSA (four equally weighted station-years, not an independent national benchmark). seNorge is closer in all four comparisons. Tromsø 2010 quality-0 subset: 22 matched days; Frost 2.56 in, seNorge 3.14 in (+22.4%), CHELSA 3.59 in (+39.9%). Other station-years are all quality 2; Tromsø 2010 has 343 quality-2 days. CHELSA is wetter than Frost in every tested Tromsø month, not solely winter. Bergen discrepancy is smaller, so avoid a Norway-wide correction factor. Prefer seNorge rr as the regional candidate for total precipitation, pending independent or held-out station testing. Keep CHELSA as globally available historical candidate, not a production default for Norway. Station undercatch, model dependence and day-boundary mismatch still limit interpretation. Monthly results preserved in the snow research workbook. Test runtime 1223.1 seconds (~20.4 minutes).

Research scripts: test_frost_snow_stations.py, test_frost_snow.py, test_frost_snow_gaps.py, test_senorge_snow.py, test_senorge_snowgaps.py, test_senorge_snowdepth.py, test_senorge_precip.py, test_norway_prcp.py. Source references: [NVE GTS API](https://api.nve.no/doc/gridtimeseries-data-gts/), [NVE snow model description](https://www.nve.no/media/11700/hvordan-lages-sn%C3%B8kartene-i-senorge-og-xgeo.pdf), [NVE correction documentation](https://www.nve.no/Media/4816/weatherandsnowdata_v2_en.pdf), [seNorge 2018 paper](https://essd.copernicus.org/articles/11/1531/2019/), [CHELSA daily](https://www.chelsa-climate.org/datasets/chelsa_daily), [Frost conventions](https://frost.met.no/concepts2.html).

**Next implementation step:** design the registry and target-selection interfaces against the Phase 0 geographic contract while continuing national archive validation. Do not hard-code an unvalidated global fallback or confidence ranking.

## 10. Finland FMI and Sweden GridClim experiments — 2026-12-26

### Finland: daily interpolated observations, 1 km

Compare FMI WFS daily observations by FMISID against annual NetCDF-4/HDF5 on AWS (Snow, RRday, Tday; Rh also verified available). EPSG:3067, nearest grid cell, historical coordinates from WFS. Range requests supported (206); files approx 1.1 GB per variable/year, contiguous rather than chunked in sampled files. Cache raw WFS responses and extracted daily point arrays. Preserve native grid coordinates, distance, data units, fill value -1.175494e38 and time labels. Do not generalize fill codes from WFS to gridded data. Daily precipitation is 06 UTC to next 06 UTC, temperature day mean and snow depth sampled at 06 UTC with date labels checked separately.

Special processing: station snow -1 signifies no snow; normalize to 0 cm for measurable station depth, retaining raw code. Station snow 0 means no snow at the measurement site but nearby open areas have snow; distinguish from -1 as provenance. Precipitation -1 = dry, 0 = trace (<0.1 mm); normalize to zero for recorded totals while retaining distinct raw values. NaN is missing. First six station-years initially had 1,146 valid no-snow days excluded; correcting the adapter and replaying the cached data recovered all six years with no grid re-download.

| Station | Year | Snow matched / expected | Depth bias (cm) | Depth MAE (cm) | Cover days obs / grid | Cover agreement | PRCP bias | Temp MAE (°C) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Sodankylä | 1995 | 365/365 | +0.84 | 0.85 | 218 / 218 | 100% | +0.6% | 0.057 |
| Sodankylä | 2005 | 365/365 | +0.48 | 0.59 | 200 / 200 | 100% | -0.3% | 0.024 |
| Sodankylä | 2010 | 365/365 | +0.61 | 0.61 | 203 / 203 | 100% | -0.0% | 0.021 |
| Helsinki | 1995 | 365/365 | +0.32 | 0.33 | 112 / 112 | 100% | -0.0% | 0.201 |
| Helsinki | 2005 | 365/365 | +0.24 | 0.24 | 98 / 98 | 100% | -0.9% | 0.166 |
| Helsinki | 2010 | 365/365 | +0.47 | 0.47 | 144 / 144 | 100% | -0.3% | 0.120 |
| Rovaniemi Apukka | 1995 | 279/365 | +1.29 | 1.29 | 172 / 172 | 100% | +0.8% | 0.195 |
| Rovaniemi Apukka | 2005 | 365/365 | +1.26 | 1.29 | 180 / 180 | 100% | -0.3% | 0.118 |
| Rovaniemi Apukka | 2010 | 365/365 | +1.33 | 1.33 | 183 / 184 | 99.7% | +0.8% | 0.168 |

All nine station-years have full precipitation and temperature matches (3,285 days each). Snow matched 3,199/3,285; 3,198 agree at >=1 cm; all grid days available. Apukka 1995 retains 86 genuinely missing observations; its cover counts and longest run are matched-day measures, not full observed year totals. Snow-depth bias positive across sample; longest matched calendar-year run equal for all nine sample years. Airport FMISID 101920 returned no station position for all three sample years; alternative Apukka 101933 succeeds. Apukka coordinates changed from 66.57819, 26.01425 in 1995 to 66.57944, 26.01094 in 2005/2010, about 202 m; reason unverified. Station identity does not imply spatial consistency.

**Decision:** FMI gridded observations preferred Finnish candidate for total precipitation, temperature climatology, depth and persistence, not fresh snowfall or independent validation away from contributing stations. Temperature trends remain planned from consistent ERA5, pending validation. FMI grid uses station observations and elevation covariates (kriging). Preserve observation-dependence caveat. Original six station-years took 1,801.09 sec; cache replay plus Apukka new extractions took 1,082.85 sec. References: [FMI 1 km grid](https://en.ilmatieteenlaitos.fi/gridded-observations-on-aws-s3), [FMI variable conventions](https://www.ilmatieteenlaitos.fi/neuvoja-havaintosuureisiin). Script: test_fmi_annual.py.

### Sweden: GridClim screening (1990)

SMHI station archives are semicolon CSV with metadata and variable-specific validity periods. Snow depth in m, 06 UTC, -0.01 trace and -0.02 patchy cover preserved as codes and mapped to zero for >=1 cm threshold (not proof of no snow). Precipitation uses representative day with actual accumulation interval; temperature uses representative day and midnight boundary. Keep G (green) and Y (yellow) quality categories separate; duplicates excluded if conflicting. Kiruna Airport elevation 442 m in selected historical years vs 459 m afterward; cause unverified.

GridClim 2.5 km, 1961–2018 monthly NetCDF, Lambert conformal conic from CRS metadata. snd m -> cm, pr kg m^-2 s^-1 -> daily mm by actual time-bound seconds, tas K -> °C. 1990 observed and grid periods aligned to within 1 sec for pr and tas; snd at 06 UTC. Extract all three sites per monthly file and cache points. Full 365 days per variable and site. Results:
| Station | Snow matched | Depth MAE (cm) | Cover obs / matched grid | Agreement | PRCP bias | Temp MAE (°C) |
| --- | --- | --- | --- | --- | --- | --- |
| Kiruna Airport | 295/365 | 1.77 | 182/183 | 99.7% | +3.8% | 0.56 |
| Östersund-Frösön Airport | 363/365 | 0.98 | 130/146 | 93.9% | +12.7% | 0.38 |
| Stockholm-Observatoriekullen | 17/365 | 0.75 | 13/11 | 76.5% | +5.6% | 0.32 |

Östersund longest recorded cover 77 days vs full grid 103 days; sparse Stockholm record cannot validate annual persistence. All temperature observations Y, not G; all precipitation G. Station snow G except one Y at Östersund. Do not equate low depth MAE or all-day cover accuracy with persistence accuracy; sparse days can distort both. Grid incorporates observations. 1984–1993 daily data subsequently acquired; 1993 RR/TG benchmark used in section 12. Independent stations/periods remain necessary before production. Script test_smhi_annual.py, elapsed 1590.2 sec. [SMHI GridClim documentation](https://www.smhi.se/download/18.18f5a56618fc9f08e832d738/1717806100195/RMK_118%2520%2520SMHI%2520Gridded%2520Climatology.pdf).

### Nordic Gridded Climate Dataset (NGCD)

Candidate for consistent cross-border 1 km precipitation and temperature. Norway, Sweden, Finland; no snow-depth or fresh snowfall fields. Release 26.09 (1961–June 2026 documented), March/September full updates; use two interpolation variants and retain source version. THREDDS root and version catalog returned unauthenticated HTTP 200; RR/TG/TN/TX subcatalogs listed. OPeNDAP extraction subsequently succeeded for both RR and TG variants; see section 12. NGCD-1 elevation-related precipitation adjustments; NGCD-2 smoother field. Input station data non-homogenized; daily RR time bounds end 06 UTC on labeled day, verify representative date alignment against station windows before comparing. [THREDDS catalog](https://thredds.met.no/thredds/catalog/ngcd/catalog.html); [NGCD guide](https://confluence.ecmwf.int/spaces/CKB/pages/278546882/Nordic+Gridded+Climate+Dataset+%28NGCD%29+Product+User+Guide+%28PUG%29). Both variants have now been compared against station evidence; see section 12 for the provisional selection.

## 11. Dataset lifecycle management

**Agreed retention principle:** cache everything until evidence supports discarding it, subject to licensing and storage limits. Retain original downloaded assets/response bytes when acquired, immutable extracted native values, timestamps, quality flags, code meanings, native units, coordinates, inventory history, checksums, versions, validation and comparison results. A remote point extraction need not retrieve an entire global file by default; keep enough original material for replay and record the extraction request. Normalize and calculate in separately versioned downstream stages. Cache identities must include source release/asset, variable/time, spatial target, sampling strategy; normalization and analysis identities include code/config version. Distinguish a data update from a processing correction. Do not discard data by age without an explicit retention decision and dependency check.

**Proposed dedicated Dataset Update Worker:** independently check source inventories, release catalogs, timestamps, ETags, size/checksums where supported, and missing/revised periods. Record last attempted/successful check, next due check, retry/backoff, source policy, last discovered version and current validated version. Source-specific polling frequency; no assumption that historical files never change. Queue idempotent acquisitions only for additions or changed assets, not bulk re-download by default. Distinguish unavailable, failed and unchanged states. Failure of one upstream must not block checks for others.

Acquisition workers fetch or resume and persist raw data; validation workers check integrity/schema, units and coverage; processing workers normalize and calculate; place/geography worker maintains geography versions. Stage new assets before atomically publishing validated releases; keep prior validated release serving while replacements are evaluated. Reprocess only affected dependent outputs on source/adapter changes. Preserve dependency records and impact scope. Use explicit data lineage, reproducible versions and restartable jobs; worker/thread count and orchestration platform remain implementation decisions.


## 12. NGCD precipitation and temperature: station-year comparison (2026-12-28)

**Decision for the next experiment, not production certification:** use NGCD 26.09 Type 2 daily total precipitation (RR) with Type 1 daily mean temperature (TG) for Norway, Sweden and Finland. Keep both variants and the national station/grid comparators in the cache. These tests establish agreement at selected stations, not independent spatial accuracy or actual fresh snowfall performance. NGCD does not supply fresh snowfall or snow depth; Denmark and Iceland require separate sources.

### Annual precipitation

One complete calendar year per station (Finland 1995, Sweden 1993, Norway 2020). Both variants and the reference match all 4,020 station-days. National grid = FMI RRday, SMHI GridClim or seNorge respectively. Totals and daily mean absolute errors (MAE) in mm; bias = (grid total / observed total − 1) × 100.

| Station | Year | Days | Obs total | National total | T1 total | T2 total | National MAE | T1 MAE | T2 MAE | T1 bias % | T2 bias % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Sodankylä | 1995 | 365 | 560.10 | 563.68 | 652.30 | 545.10 | 0.029 | 0.288 | 0.062 | +16.46 | -2.68 |
| Helsinki | 1995 | 365 | 548.80 | 548.70 | 582.20 | 577.10 | 0.044 | 0.167 | 0.112 | +6.09 | +5.16 |
| Apukka | 1995 | 365 | 508.20 | 512.27 | 553.90 | 512.10 | 0.048 | 0.168 | 0.038 | +8.99 | +0.77 |
| Kiruna | 1993 | 365 | 606.90 | 616.34 | 875.10 | 600.70 | 0.457 | 0.768 | 0.031 | +44.19 | -1.02 |
| Östersund | 1993 | 365 | 521.30 | 595.33 | 726.00 | 542.00 | 0.410 | 0.592 | 0.083 | +39.27 | +3.97 |
| Stockholm | 1993 | 365 | 608.50 | 595.62 | 634.70 | 601.40 | 0.502 | 0.098 | 0.121 | +4.31 | -1.17 |
| Tromsø | 2020 | 366 | 1335.20 | 1663.00 | 1331.60 | 1332.50 | 1.003 | 0.260 | 0.249 | -0.27 | -0.20 |
| Bergen | 2020 | 366 | 3054.80 | 3343.80 | 3780.70 | 3311.70 | 0.952 | 2.013 | 0.791 | +23.76 | +8.41 |
| Bøverdal | 2020 | 366 | 622.10 | 791.00 | 1261.90 | 634.80 | 0.461 | 1.766 | 0.072 | +102.85 | +2.04 |
| Fokstugu | 2020 | 366 | 442.60 | 570.10 | 928.80 | 457.00 | 0.354 | 1.470 | 0.056 | +109.85 | +3.25 |
| Finsevatn | 2020 | 366 | 1290.80 | 1795.20 | 2807.30 | 1273.30 | 1.521 | 4.242 | 0.108 | +117.49 | -1.36 |

Type 2 RR has lower absolute annual bias at 11/11 stations and lower daily MAE at 10/11 (Stockholm exception). Mean absolute annual bias across stations is approximately 2.73% for Type 2 versus 43.05% for Type 1; these are unweighted station averages, not spatially representative regional error. Bøverdal (700 m), Fokstugu (973 m) and Finsevatn (1210 m) Type 1 totals exceed gauge observations by 103%, 110% and 117%; Type 2 biases are +2.04%, +3.25% and −1.36%. Do not introduce an altitude-based switch. Type 1 elevation adjustments and gauge undercatch may explain some differences; better gauge reproduction does not establish true mountain precipitation. Investigate gauge catch and independent off-station data. Type 2 has rare significant daily discrepancies, e.g. Sodankylä 1995-10-28 (23.3 observed vs 7.2 grid) and Helsinki 1995-07-19 (0.4 vs 19.5); adjacent days did not reveal a simple one-day shift. Bergen Type 2 annual bias +8.41%; retain uncertainty.

### Daily mean temperature and freezing diagnostic

Bias = mean(grid minus station); MAE = mean absolute daily difference, °C. National comparison = FMI Tday or GridClim tas; Norwegian national grid temperature not evaluated in this experiment.

| Station | T1 bias | T1 MAE | T2 bias | T2 MAE | Wet days | T1 sign disagreements | T2 sign disagreements | T1 observed RR on disagreement days (mm) | T2 observed RR on disagreement days (mm) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Sodankylä | -0.029 | 0.042 | -0.038 | 0.298 | 231 | 0 | 3 | 0.00 | 5.10 |
| Helsinki | -0.142 | 0.147 | -0.519 | 0.620 | 185 | 1 | 5 | 0.60 | 4.30 |
| Apukka | +0.029 | 0.032 | +0.324 | 0.528 | 186 | 0 | 1 | 0.00 | 0.20 |
| Kiruna | +0.047 | 0.052 | -0.035 | 0.509 | 181 | 0 | 0 | 0.00 | 0.00 |
| Östersund | +0.138 | 0.138 | -0.173 | 0.380 | 143 | 0 | 0 | 0.00 | 0.00 |
| Stockholm | -0.687 | 0.687 | -0.581 | 0.598 | 171 | 5 | 4 | 15.10 | 13.90 |
| Tromsø | +0.040 | 0.437 | +0.339 | 0.512 | 271 | 8 | 10 | 23.60 | 49.90 |
| Bergen | -0.581 | 0.582 | -1.148 | 1.166 | 282 | 0 | 3 | 0.00 | 25.80 |
| Bøverdal | -1.511 | 1.511 | -1.935 | 2.258 | 226 | 27 | 42 | 85.40 | 137.60 |
| Fokstugu | -0.213 | 0.213 | -0.673 | 0.764 | 231 | 2 | 8 | 2.40 | 4.50 |
| Finsevatn | -0.929 | 0.929 | -0.692 | 1.273 | 283 | 15 | 21 | 55.80 | 96.60 |

Type 1 TG lower daily MAE at 10/11 stations. Unweighted mean station MAE, recalculated from individual reported results: 0.434°C vs 0.810°C (Type 2), a 46.4% reduction. Total wet station-days 2,390; Type 1 and Type 2 differ from the observed daily mean freezing classification on 58 and 97 of these days respectively, associated with 182.9 vs 337.9 mm of observed precipitation. A sign disagreement is (observed mean ≤ 0°C) differing from (grid mean ≤ 0°C), not measured rain/snow phase. Stockholm Type 1 is colder (−0.687°C bias) than Type 2 (−0.581°C); Bøverdal Type 1 still −1.511°C, with 85.4 mm precipitation on 27 disagreement days. Finsevatn cold bias worsens from −0.692°C to −0.929°C even though MAE improves. Retain these exceptions for elevation/coastal and precipitation-phase tests.

### Extraction, time windows and quality

- Both RR and TG have dimensions time,Y,X = 1,2020,1550 per tested file, native LAEA (+lat_0=52, +lon_0=10, +x_0=4321000, +y_0=3210000; GRS80). Sample nearest projected cell. Preserve release, interpolation variant, coordinates, selected cell and distance, native units, bounds and any source flags. RR kg/m² is numerically mm liquid equivalent; TG Kelvin minus 273.15 gives Celsius; negative Celsius is valid. TN and TX are available but untested.
- RR and TG nominal interval is previous 06 UTC to labeled file date 06 UTC. FMI RRday and SMHI precipitation label the *start* date D, so use NGCD file D+1 (e.g. Finnish 1995-12-31 -> 1996-01-01). Norway Frost PT6H labels the *end* date D: use file D. Validate actual time bounds rather than the console label. Finnish and Swedish daily station temperature windows differ from 06–06; use same RR-linked comparison date, record mismatch, do not treat 75/25 adjacent mean proxy as observed truth.
- Type 1 RR time coordinate erroneously decoded as 1900 on tested files; bounds confirm the intended date. Type 1 TG tested files have a per-file time epoch and zero raw time with unitless bounds encoded against 1900; inherited per-file epoch misdecodes bounds. Apply explicit 1900 epoch only for the confirmed metadata pattern, validate exact intended window, preserve original units/raw bounds, reject inconsistent records. Capture metadata before closing NetCDF handles.
- Frost PT6H temperature quality code 2 for all tested records; midnight observations generally have better quality codes and nearly identical annual means, which is not proof of daily agreement. Preserve flags; shared observations in interpolation grids prevent independent validation. Some precipitation flags require further screening; reproduce metrics with quality-policy sensitivity.
- Evidence: console results from compare_precip_year.py, compare_precip_sweden.py, compare_precip_norway.py, compare_precip_mountains.py, compare_temp_finland.py, compare_temp_sweden.py, compare_temp_norway.py and corresponding *_type1.py; workbook NGCD Precipitation and NGCD Temperature tabs. Data acquisition scripts test_thredds*.py cache by source release, variable, type, date and station group; no redownload needed for replay.

### Next experiments and cache organization

1. Validate fresh snowfall separately from net snow-depth change. Use RR Type 2 and TG Type 1 as initial inputs; experimental wet-bulb phase fraction and variable snow/liquid ratio also need coincident humidity, wind and pressure. Obtain these separately, match accumulation windows, retain source and uncertainty. Daily averages may miss mixed-phase or timing effects; validate against measured fresh snowfall/phase on held-out sites and years, use snow depth only as a plausibility check.
2. Retain source-specific data acquisition: Denmark DMI and Iceland IMO grids are leads, not yet validated here; verify availability, history and access. National snow-depth products remain separate.
3. Experimental directory plan (migration completed for the tested scripts and caches): move caches to early-testing/cache (provider-specific subdirectories ngcd and fmi, preserving NGCD version/variable/group and file identities); separate climate/precip, climate/temps, climate/snowfall and reusable climate/common helpers. Centralize root paths in early-testing/common/paths.py; use root-relative absolute paths, not current working directory. Inventory imports and reference files, stop active downloaders before moving, verify identical cache counts/contents and replay cached comparisons. Shared reference CSV/XML files must remain accessible to both temperature and precipitation. No cache invalidation or redownload solely for reorganization.


## 13. Fresh snowfall model and corrected precipitation experiments — 2026-12-28

### Experimental protocol

Use the shared, importable snowfall model in climate/snowfall/snow_model.py so a change to phase or snow density is explicit and reproducible across providers. Precipitation is liquid equivalent in mm, temperature in °C, relative humidity as a fraction, surface pressure in hPa, and wind in m/s. The experimental phase fraction is clamp((1 − wet-bulb °C)/2, 0, 1); the wet-bulb solver uses a psychrometric approximation. Frost RH relative to water is a working assumption; CHELSA humidity uses ice below freezing in the existing experiment. Snowfall liquid equivalent is precipitation × snow fraction; snowfall depth is that liquid equivalent × snow/liquid ratio. Experimental fresh-snow density = clamp(109 + 6 × temperature + 26 × sqrt(wind), 50, 450) kg/m³; SLR = 1000 / density. Keep this formula and its coefficient unchanged as the baseline, not a validated universal physical relationship.

Tromsø Frost station SN90450 (69.6537°N, 18.9368°E, 100 m), calendar 2020: RR and TG end-date labels cover previous 06 UTC through date 06 UTC. Hourly RR labels the ending hour; use the beginning atmospheric sample in the hourly approximation. Daily temperature uses PT6H (all quality code 2), annual mean 4.092°C; midnight mean 4.093°C is not a daily alignment substitute. Daily Frost precipitation 1,335.20 mm (366/366); hourly sums 1,335.30 mm (366/366; MAE 0.001 mm); hourly-derived daily TG mean 4.089°C (daily MAE 0.089°C). Hourly T, RR, RH and surface pressure each 8,784/8,784 quality-0 records; wind 8,784/8,784 returned, 8,775 accepted (codes 0/1). Daily atmospheric input coverage 365/366 using >=23 accepted hours per element; Oct 25 lacks sufficient wind (22 hours); 3.9 mm precipitation excluded. RH daily mean about 76.7%, wind 3.421 m/s, pressure 990.712 hPa. Hourly model excludes five additional dates with missing atmospheric samples during precipitation.

Fresh snowfall reference has 223/366 accepted daily records (codes 0:57, 1:2, 2:164), a 242.91-inch subtotal, **not** a complete measured annual total. No assumption that absent summer records are zero. Use only identical dates for model comparisons, including observed zeros. The quality 0/1 subset of 59 days has 27.17 inches observed, Frost-input model 16.98 inches (-37.5%) and NGCD-input model 13.57 inches (-50.0%). These subset and full-record differences do not establish which instrument or model is wrong.

### Daily versus hourly model (219 common reference days)

| Method | SWE (in) | Estimated snow (in) | Bias | Daily MAE (in) | Effective SLR |
| --- | ---: | ---: | ---: | ---: | ---: |
| Station daily | 20.85 | 142.66 | -38.37% | 0.569 | 6.84 |
| Hourly-derived daily | 20.70 | 141.73 | -38.78% | 0.574 | 6.85 |
| Hourly phase only | 20.10 | 137.44 | -40.63% | 0.578 | 6.84 |
| Fully hourly | 20.10 | 140.25 | -39.41% | 0.571 | 6.98 |

Observed fresh snow on these identical 219 dates = 231.50 in; common model-input days = 360/366. Daily reference total differs from the 223-day comparison, so do not compare the raw totals across samplings. The more detailed hourly calculation did not resolve the low modeled snowfall in this pilot; retain daily modeling for aggregate estimates provisionally, and test mixed-phase events separately.

### Density/wind sensitivity (no calibration adopted)

| Wind coefficient | Tromsø Frost snow (in) | Tromsø NGCD snow (in) | Stampede Pass bias | Flagstaff bias | Revelstoke bias |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 26 | 148.99 | 131.99 | +10.2% | -10.7% | -35.5% |
| 19.5 | 163.18 | 144.44 | +15.7% | -3.4% | -32.4% |
| 13 | 180.41 | 159.53 | +22.0% | +5.3% | -29.6% |
| 6.5 | 201.84 | 178.23 | +29.1% | +15.9% | -27.4% |
| 0 | 229.26 | 202.08 | +37.2% | +29.3% | -25.3% |

Tromsø uses 223 matched reference dates. CHELSA comparisons use 31 days each: Stampede Pass Dec 1984 (114.76 in observed), Flagstaff Dec 1984 (28.74 in), Revelstoke Dec 1990 (89.45 in). Lower wind coefficient increases estimated snowfall but does not improve every site. Do not tune a universal parameter from four cases. Apparent SLR among 38 near-all-snow events varied with wind; samples are small and gauge catch, accumulation, drift and density are confounded. A snow-with-zero-precipitation check found only one day (Nov 26, 1 cm); no evidence of systematic double counting by the observer. Shared station RR and interpolated RR agreement does not establish independent accuracy.

### Corrected seNorge precipitation: direct THREDDS vs NVE GTS

| RR source | Annual 2020 total (mm) | Difference from Frost |
| --- | ---: | ---: |
| Frost | 1335.20 | 0% |
| NGCD Type 2 (26.09) | 1332.50 | -0.20% |
| NVE GTS seNorge rr | 1663.00 | +24.55% |
| MET Norway seNorge_2018 direct rr (23.11) | 1642.09 | +22.98% |

All 366 daily values available. Direct archive global version 23.09, RR variable version 23.11, [release DOI](https://doi.org/10.5281/zenodo.8254460). Archive OPeNDAP: https://thredds.met.no/thredds/dodsC/senorge/seNorge_2018/Archive/seNorge2018_2020.nc. Direct RR native kg/m² numerically equals mm liquid equivalent; UTM zone 33, station coordinates 652672.13, 7732175.64 m; cell center 652500, 7732500 m, index (Y=267, X=727), 367.2 m away. Time bounds and all 366 ending dates at 06 UTC verified. NVE and direct annual totals differ by -20.91 mm (-1.26% relative to NVE), but daily MAE 0.474 mm; only 163/366 within 0.1 mm (small floating-point tolerance). Largest daily differences: Oct 30 -5.61 mm, May 8 -3.76, Mar 22 +3.37, Jan 2 +3.28, Aug 16 -2.91 (direct minus NVE). Do not treat the two access routes as identical series or attribute all RR differences solely to undercatch. Direct RR is the adjusted precipitation candidate; unadjusted RRa from the same release is not yet extracted. NVE's exact release/correction equivalence remains unverified.

### Snowfall impact, all six inputs on the same 223 reference dates

All use identical Frost RH, wind, pressure, wet-bulb fraction and density coefficient 26. Reported bias and MAE use the daily fresh-snow reference, not annual precipitation.

| RR + TG source | SWE (in) | Estimated snow (in) | Bias | Daily MAE (in) |
| --- | ---: | ---: | ---: | ---: |
| Frost + Frost | 21.79 | 148.99 | -38.67% | 0.587 |
| NGCD RR2 + TG1 | 19.27 | 131.99 | -45.66% | 0.617 |
| NVE RR + Frost | 30.44 | 208.34 | -14.23% | 0.489 |
| NVE RR + NGCD TG1 | 27.49 | 188.20 | -22.53% | 0.524 |
| THREDDS RR + Frost | 31.08 | 213.02 | -12.31% | 0.514 |
| THREDDS RR + NGCD TG1 | 28.22 | 193.31 | -20.42% | 0.547 |

Observed = 242.91 in. Direct corrected RR with Frost TG closes about 68% of the original Frost-model snowfall deficit; direct RR with NGCD TG1 closes about 55% of the original NGCD-model deficit. Direct RR has lowest absolute cumulative bias; NVE RR + Frost TG has lowest daily MAE. Changing precipitation alone substantially improves this pilot, without retuning SLR. Undercatch is a plausible explanation, not isolated causation; phase, measurement quality, gauge exposure and interpolation may also contribute. Do not select a production source from this single station-year.

**Provisional source policy:** NGCD Type 2 RR for gauge-equivalent precipitation agreement, Type 1 TG for daily temperature in Norway/Sweden/Finland. For physical fresh snowfall in Norway, retain seNorge corrected RR as a strong candidate for further validation; keep NGCD, Frost and NVE comparisons. No altitude-only rule. Direct snowfall/depth products remain separate. Do not conflate total precipitation, solid water equivalent and fresh snow depth.

### Next experiments

1. Retrieve unadjusted RRa from the same seNorge_2018 RR 23.11 release by point extraction, if available. Verify version, units, CRS, coordinates and time bounds; avoid downloading full multi-decade grids solely for one station. Compare RR and RRa on common dates with the unchanged model to isolate the published adjustment. If unavailable, contact provider; do not infer it by subtracting NGCD.
2. Test additional station-years and independent/off-station sites, especially maritime, inland, mountain and borderline-freezing climates. Audit gauge/shield and snowfall measurement methods and quality flags; distinguish correction for true precipitation from reproducing gauge values. Separate fitting/calibration from held-out evaluation.
3. Assess phase using independent snow/rain occurrence or precipitation-phase records where available. Test alternative density methods and humidity conventions only with clearly identified changes.
4. Record observed, modeled and missing days separately. Keep daily modeling for aggregate experiments unless additional evidence supports hourly complexity.

### Reproducibility and implementation

Centralized experimental caches under early-testing/cache/{ngcd,fmi,smhi,smhi_grid,chelsa,frost,senorge,imo}; shared path definitions in early-testing/common/paths.py; code under climate/precip, climate/temps, climate/snowfall. Cache migration verified by file counts and replay; initial clean repository migration commit b1e16b9. Exclude caches and credentials from version control. Preserve raw hourly and daily Frost responses; cache derived date-value maps separately. NVE cache SN90450_2020_nve_rr.json; direct archive cache SN90450_2020_senorge2018_rr_23.11.json includes source URL, variable/version, cell, coordinates, distance, units and daily values; atomic write. Relevant scripts: fetch_frost_hourly_snow_inputs.py, fetch_frost_hourly_precip_temp.py, frost_daily_inputs.py, compare_snowfall_norway.py, compare_snowfall_hourly_norway.py, test_senorge_thredds.py, test_chelsa_snowfall.py. Evidence: local console outputs from experiments on 2026-12-28; companion workbook Snowfall Model Tests.


## 14. United States inhabited-location and climate provider pilot — 2026-12-29

### Geography: change only one variable at a time

The nine-place pilot compares the original Census/Picker anchor, OSM locality node and GHSL population-weighted representative point. Keep the climate dataset, period and extraction method fixed while testing coordinates. After choosing the populated point, compare datasets at that point; validate gridded values at actual NOAA station coordinates, not at the town point.

Census GEOID identifies the administrative place; OSM locality node identifies the town center (useful for walkability); GHSL SMOD 2020 at 1 km identifies a settlement and the 100 m population raster weights its representative point. USGS EPQS supplies elevation. The pilot resolved eight ordinary SMOD settlements, then Truckee with a population-component fallback. Use a validated OSM locality point as a documented fallback when the population method fails, not an arbitrary administrative centroid. GHSL settlement population is not necessarily municipal population: Fargo's contiguous settlement includes neighboring jurisdictions. Large or topographically varied settlements may need representative occupied-cell samples rather than one centroid. Truckee's OSM seed was class 12 (low-density rural); its seed component population was 5,050.9, associated urban component 5,130.3 and combined selected settlement 5,814.0 (overlapping sets, not additive). The combined center is a provisional representative point, not a claim to locate every Truckee resident. OSM seed identity and plausible settlement association must be checked.

| Town | GEOID | Population latitude | Population longitude | Picker elevation (ft) | OSM elevation (ft) | Population elevation (ft) | PRISM Census ppt (in) | PRISM population ppt (in) | PRISM Census mean (°F) | PRISM population mean (°F) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Flagstaff | 0423620 | 35.195820 | -111.638590 | 6833.8 | 6910.0 | 7004.9 | 19.45 | 19.98 | 48.04 | 47.75 |
| Truckee | 0680588 | 39.321946 | -120.178724 | 6654.8 | 5816.8 | 5984.3 | 32.88 | 27.61 | 43.84 | 43.88 |
| Telluride | 0876795 | 37.938227 | -107.815305 | 8751.5 | 8788.9 | 8774.3 | 24.24 | 24.24 | 38.59 | 38.59 |
| Marquette | 2651900 | 46.548271 | -87.405866 | 696.4 | 668.2 | 764.3 | 29.98 | 30.12 | 42.30 | 42.03 |
| Duluth | 2717000 | 46.813848 | -92.083121 | 972.8 | 689.6 | 1055.4 | 30.50 | 31.20 | 40.08 | 39.76 |
| Fargo | 3825700 | 46.859222 | -96.813909 | 901.2 | 902.6 | 903.9 | 24.16 | 24.17 | 41.81 | 41.81 |
| Bend | 4105800 | 44.054606 | -121.302418 | 3637.0 | 3624.9 | 3651.0 | 11.05 | 10.94 | 46.96 | 46.96 |
| Leavenworth | 5338845 | 47.596509 | -120.665447 | 1170.1 | 1173.4 | 1182.5 | 20.49 | 21.34 | 49.69 | 49.50 |
| Roslyn | 5360055 | 47.222748 | -120.995351 | 4472.9 | 2248.4 | 2251.6 | 68.01 | 36.86 | 41.14 | 45.23 |

PRISM 1991–2020 normal, approximately 800 m (30 arc-second). Roslyn's original Census anchor (47.27003, -121.141205) is about 12 km from the inhabited center; changing only the point drops elevation by 2,221.3 ft using rounded displayed endpoints (the program reported -2,221.2 ft), precipitation by 31.15 in and raises annual mean temperature by 4.09°F. Truckee drops about 671 ft and 5.27 in/year precipitation; annual mean temperature changes only +0.04°F. Duluth's OSM node is substantially lower than the inhabited point. These are geographic sampling differences, not proof any grid is wrong. Roslyn and Truckee are regression cases for climate lookup; keep Census, OSM and population center distinct, and invalidate derived climate/elevation on geography version changes.

### CONUS annual normals: primary provider decision

Compare PRISM and Daymet on the same nine population points and 1991–2020 years. Daymet was wetter in all nine and warmer in eight. Then use NOAA station normals at native station coordinates to remove the town-location variable. From the 15,615-station inventory, screen candidates within 30 km, and for the annual-grid comparison use the tested 15 km / 500 ft geographical screen and the same S/R stations for both datasets. Preserve NOAA flags and reported years. 

| Period | Variable / units | Provider | Accepted station references | Mean signed error (grid minus NOAA) | Mean absolute error |
| --- | --- | --- | ---: | ---: | ---: |
| 1991–2020 | Annual precipitation (in/year) | PRISM | 17 | -0.482 | 0.873 |
| 1991–2020 | Annual precipitation (in/year) | Daymet | 17 | +1.665 | 1.866 |
| 1991–2020 | Annual mean temperature (°F) | PRISM | 20 | +0.086 | 0.737 |
| 1991–2020 | Annual mean temperature (°F) | Daymet | 20 | +0.915 | 1.264 |
| 1981–2010 | Annual precipitation (in/year) | CHELSA V2.1 BIO12 | 16 | +2.507 | 2.588 |
| 1981–2010 | Annual mean temperature (°F) | CHELSA V2.1 BIO1 | 17 | +1.915 | 2.071 |

PRISM has 53% lower precipitation MAE and 42% lower temperature MAE than Daymet on paired references. Truckee's four temperature references give PRISM MAE 0.259°F and Daymet 2.232°F. PRISM is the initial preferred provider for CONUS temperature and total precipitation. Daymet remains a North American alternative and possible Canadian primary subject to Canadian tests. Alaska/Hawaii and coverage outside CONUS are not established by this pilot. Do not extrapolate the station results to seasonal extremes, daily phase or snowfall, or automatically correct all Daymet/CHELSA values by mean bias. NOAA station observations may also contribute to the grids; agreement is not independent validation, and stations sharing grid cells are correlated. 

CHELSA V2.1 BIO1 and BIO12 were successfully sampled for the older NOAA normal period (19 of 21 requested stations returned; use C/S/R reference flags, excluding Q for the summaries). BIO1 raw × 0.1 − 273.15 yields °C, BIO12 raw × 0.1 yields mm. CHELSA's older-period precipitation and temperature generally exceeded their corresponding NOAA normals; notable Truckee/Boca and Flagstaff temperature errors. **Do not rank CHELSA directly against the newer PRISM/Daymet metrics.** Periods, eligible station sets, flags and potentially station locations differ. Retain CHELSA as a global fallback candidate. Standardize the three-provider comparison when identical years and common stations/coordinates/quality policy are available. Monthly archive access is unresolved (2020 404 on original route, alternate object store returned 403); a delivery problem is not a scientific finding. No global correction or cross-region rejection has been adopted.

### Snowfall: observed normals first, then coverage-aware alternatives

NOAA 1991–2020 snowfall normals provide plausible screened candidates for eight of nine towns, not final town-specific estimates. Flagstaff airport 90.1 in (P/22 years), Truckee RS 206.6 (P/16), Telluride 4WNW 130.8 (P/21), Marquette 102.0 (P/19), Duluth airport 90.2 (S/29), Fargo airport 51.4 (S/29), Bend 21.6 (P/10), Leavenworth 3 S 80.2 (P/14). P = provisional, S = standard; retain the actual normal flag and years. Nearby substitutes can have markedly different snowfall (Truckee Donner 182.9 in, Boca 98.4; Marquette higher-elevation station 196.8); station location and terrain matter. Roslyn lacks a usable published snowfall normal within the 30 km search. Cle Elum is 7.26 km and 352 ft below the populated point; Easton is 14.62 km and 82 ft below but on a different precipitation gradient. Do not substitute either uncritically.

GHCN-Daily raw SNOW coverage for 1991–2020: Cle Elum 1,491/10,958 accepted days and Easton 2,290/10,958; zero complete calendar years at either. Easton 2006–2012 Jan–Mar coverage 631/632; April 187/210, November 128/210, December 203/217. Missing snow reports occur even on wet or unknown-precipitation days with Tmin ≤ 0°C (44 such days across seven years). Warm-season reporting gaps do not establish zero snowfall. A partial sum or a seven-year seasonal subset cannot be published as a 30-year annual snowfall normal. Retain quality flags, trace, zero, missing and estimated separately; audit observation windows, station history, PRCP and temperature before any derivation. An acceptable nearby observed normal is preferred, then a defensible station-derived climatology, then a validated regional or model estimate if available, otherwise unavailable. No universal snowfall formula or automatic imputation has been approved.

### Implementation and reproducibility

- Source hierarchy is per variable and region, not one global dataset. Use a common provider contract with coverage, version, native variables/units, requested and actual period, quality/coverage, CRS and sampling position, evidence class (observed/grid/estimated), geography version and fallback reason. Snowfall remains distinct from SWE, depth and total precipitation.
- For annual temperature/precipitation use common 1991–2020 normals when possible, keep 1981–2010 comparisons as separate evidence. Daymet has 365 records per year even in leap years (includes Feb 29 and omits Dec 31); use native calendar when totaling. Daymet TG is daily midpoint of Tmin/Tmax; document convention differences.
- Workers should perform provider-specific retrieval and caching outside the user request, with idempotent writes, retry/backoff and resume. Cache versioned raw source files and point extracts; keep a separate derived climatology keyed by geographic snapshot, source release, variable, extraction method and reference period.
- Pilot scripts in early-testing/geography (and common/us_test_places.py): test_osm_centers, test_smod_centers, test_smod_clusters, test_population_centers, test_truckee_population, test_elevations, compare_prism_locations, compare_daymet_prism, test_noaa_nearby_stations, fetch_noaa_normals, test_ghcn_snow_coverage, compare_prism_noaa, compare_daymet_noaa, test_chelsa_monthly_metadata, test_chelsa_bioclim, compare_chelsa_noaa. Caches under early-testing/cache/{osm,ghsl,usgs,prism,daymet,noaa,chelsa}; no raw files in Git. NOAA normals inventory and station IDs, historical normal flags, station sampling metadata and actual comparison results retained in the provider caches.
- Reference access: [PRISM normals](https://ftp.prism.oregonstate.edu/), [Daymet point API](https://daymet.ornl.gov/single-pixel/api/data), [NOAA annual/seasonal normals](https://www.ncei.noaa.gov/data/normals-annualseasonal/), [GHCN Daily](https://www.ncei.noaa.gov/pub/data/ghcn/daily/), [CHELSA historical rasters](https://os.zhdk.cloud.switch.ch/chelsav2/GLOBAL/climatologies/1981-2010/bio/). Results are from the locally run pilot, not independently reproduced here.
- Presentation-ready decisions: coordinate separation and populated geography; PRISM primary CONUS temperature/precipitation; NOAA observed snow where suitable; explicit regional fallbacks, coverage and uncertainty. Next: same-period CHELSA comparison when access permits, Canadian reference checks, daily/seasonal climate tests, independent snow/phase validation, and implementation of provider/worker contracts.


## 15. US snowfall station availability and climate-aware selection — 2026-12-30

### Bulk NOAA acquisition: dataset-level worker, not per-place requests

Acquire NOAA 1991–2020 monthly precipitation/snow normals once per release. The tested archive is [us-climate-normals_1991-2020_v1.0.1_monthly_precipitation_by-variable_c20230404.tar.gz](https://www.ncei.noaa.gov/data/normals-monthly/1991-2020/archive/us-climate-normals_1991-2020_v1.0.1_monthly_precipitation_by-variable_c20230404.tar.gz), 20,620,010 bytes. A worker can stage and validate a release, extract just the required inventory and normal tables, normalize station IDs and metadata, then publish the new usable release atomically. Retain the last valid release if an update fails; retain provenance and historic published normals, not redundant per-town copies of the same station. Local experiment used `early-testing/cache/noaa/normals_1991-2020_v1.0.1/`.

| Extracted file | Bytes |
| --- | ---: |
| mly_inventory_30yr.txt | 1,292,494 |
| sea-snow-normal-custom-30yr.csv | 581,122 |
| mly-snow-normal-custom-30yr.csv | 2,552,669 |
| ann-snow-avgnds-custom-30yr.csv | 857,600 |
| ann-snwd-avgnds-custom-30yr.csv | 632,494 |
| mly-prcp-normal-custom-30yr.csv | 6,672,989 |
| sea-prcp-normal-custom-30yr.csv | 1,518,402 |

Join GHCN_ID to the inventory (coordinates, elevation in meters, state, name); use geodesic distances, preserve provider identity, raw flags, number of years, release, requested reference period, variable and units. The custom-unit snowfall normal is inches of fresh snowfall, not SWE or ground depth. The seasonal table includes ANN-SNOW-NORMAL and its measurement/completeness flags and years, plus MAM, JJA, SON and DJF. Do not assume seasonal/monthly values or years aggregate identically when coverage differs. Truckee RS (USC00049043) reproduced the earlier API value of 206.6 in P/16; DJF 135.7 in, MAM 54.8 in, JJA 0.9 in, SON 15.2 in. Acquisition and normalized station lookup do not depend on Picker's incomplete per-town cache.

All 5,749 annual snowfall records in the extracted file had nonnegative values and inventory metadata, of which 779 (13.6%) were S (standard) and 4,970 (86.4%) P (provisional). A provisional normal includes a shorter and/or incomplete record under the provider's rules; preserve flags and years, and never treat it as equivalent to a full 30-year series. NOAA's definitions are in the [normal-period documentation](https://www.ncei.noaa.gov/data/normals-annualseasonal/1991-2020/doc/Readme_By-Variable_By-Station_Normals_Files.txt). The availability count is for the entire extracted archive, not a count restricted to Washington or CONUS.

### Washington coverage test — 639 Census places

Screen all 639 Washington places against published annual snowfall normals, using the seven established boundary population centers, 582 verified OSM locality points and 50 Census fallbacks. This is a discovery/proximity test, not a recommendation for production coordinates or station suitability. In production use the Phase 0 representative geography and record its version. Use the station inventory rather than issuing per-place NOAA requests.

| Maximum radius | Any P/S normal | Percent of places | S only | Percent of places |
| ---: | ---: | ---: | ---: | ---: |
| 5 km | 101 | 15.8% | 1 | 0.2% |
| 10 km | 224 | 35.1% | 14 | 2.2% |
| 20 km | 449 | 70.3% | 48 | 7.5% |
| 30 km | 556 | 87.0% | 84 | 13.1% |
| 50 km | 619 | 96.9% | 142 | 22.2% |

83 places lack a station with an annual P/S normal within 30 km, including Roslyn, Cle Elum, Easton, Ellensburg and Darrington; 20 lack one within 50 km. Wider radii improve proximity coverage but do not establish representativeness, particularly across mountain barriers. Do not silently label a missing normal as zero snow. Flag Census-coordinate fallback independently from the station assessment.

### Winter climate similarity, nine-town pilot

Sample January PRISM 1991–2020 ppt and tmean monthly normals at each of the nine previously tested populated centers and all NOAA P/S annual-snowfall station candidates within 50 km. Two 30-arcsecond raster archives (`prism_ppt_us_30s_202001_avg_30y.zip`, 55.7 MiB, and `prism_tmean_us_30s_202001_avg_30y.zip`, 57.2 MiB) support 57 unique locations (nine towns and 48 deduplicated stations). Process each raster once, in its native CRS; convert temperature to °F and precipitation to inches for the comparison. Use the original nine USGS population-center elevation measurements for consistency (temporarily embedded in the experiment; replace with versioned Phase 0 output for production).

| Town | Nearby P/S candidates ≤50 km | Promising station ID | Annual fresh snow (in) | Flag/years | Distance (km) | Elev. difference (ft) | January temp difference (°F) | January precip difference |
| --- | ---: | --- | ---: | --- | ---: | ---: | ---: | ---: |
| Flagstaff | 7 | USW00003103 | 90.10 | P/22 | 6.27 | -2 | -0.20 | +11.2% |
| Truckee | 12 | USC00049043 | 206.60 | P/16 | 1.33 | -161 | +0.07 | -0.1% |
| Telluride | 7 | USC00058204 | 130.80 | P/21 | 5.26 | -128 | +1.23 | -21.3% |
| Marquette | 5 | USW00014838 | 102.00 | P/19 | 2.04 | -99 | +0.65 | +0.1% |
| Duluth | 5 | USW00014913 | 90.20 | S/29 | 9.97 | +373 | -1.71 | +0.7% |
| Fargo | 5 | USW00014914 | 51.40 | S/29 | 7.35 | -4 | -0.13 | +1.4% |
| Bend | 3 | USC00350694 | 21.60 | P/10 | 1.42 | +9 | -0.03 | -1.5% |
| Leavenworth | 4 | USC00454572 | 80.20 | P/14 | 4.28 | -55 | +0.17 | +10.2% |
| Roslyn | 1 | None suitable identified | — | — | — | — | — | — |

Differences are station minus town; percentages use town precipitation as denominator. Candidates are qualitative preliminary choices, not the output of a finalized selector. Telluride's -21.3% ppt difference, for example, is just outside the later symmetric ratio screen (minimum 0.80 of target). Do not present the eight numbers as validated town snowfall normals.

Truckee RS matches January temperature and ppt closely; Donner Memorial is closer in elevation but 32.3% wetter in January and reports 182.9 in annual snow; Boca has a standard 26-year normal but is 28.1% drier and reports 98.4 in. Marquette's nearby 102 in provisional reference is a closer match to the inhabited point than the higher-elevation standard station reporting 196.8 in. Fargo's standard airport and provisional Moorhead reference are both similar in climate and elevation (51.4 vs 52.7 in). Roslyn's only candidate (Leavenworth 3 S) is 44.45 km away, 1,124 ft lower and 31.0% drier in January despite identical PRISM mean temperature at displayed precision; do not use it automatically. These comparisons support retaining climatic similarity separately from observation quality.

### Leave-one-station-out validation

Treat each of the 48 deduplicated annual-normal stations as an unknown town, hide its own snowfall normal, and select the closest eligible *other* station from the sampled inventory. Six targets have standard normals. Compare three nested experimental rules:

- Distance: within 50 km.
- Elevation: distance rule plus absolute elevation difference ≤500 ft.
- Climate: elevation rule plus absolute January mean temperature difference ≤2°F and symmetric positive precipitation ratio (larger/smaller) ≤1.25, equivalent to candidate/target ratio 0.80–1.25.

These thresholds are a pilot, not agreed production limits; no fit or calibration performed. Use the unmodified annual snowfall normal of the selected station; no regression, interpolation or scaling. Coverage is 48/48 for distance, 43/48 for elevation, 32/48 for climate. Compare error on identical reference sets so rejecting difficult cases cannot by itself account for the improvement.

| Comparison set | Method | Targets | Bias (in) | MAE (in) | RMSE (in) |
| --- | --- | ---: | ---: | ---: | ---: |
| Distance vs elevation | Distance | 43 | +14.63 | 32.55 | 43.34 |
| Distance vs elevation | Elevation | 43 | +7.82 | 28.50 | 41.76 |
| All three (identical targets) | Distance | 32 | +12.65 | 29.13 | 40.21 |
| All three (identical targets) | Elevation | 32 | +4.78 | 21.03 | 29.76 |
| All three (identical targets) | Climate | 32 | +0.51 | 17.34 | 26.58 |
| S-only, all three | Distance | 4 | -31.03 | 33.48 | 50.43 |
| S-only, all three | Elevation | 4 | -23.25 | 25.70 | 40.66 |
| S-only, all three | Climate | 4 | -23.25 | 25.70 | 40.66 |

Bias = prediction minus reference annual snow; MAE/RMSE are annual inches. On the common 32 targets, adding elevation improves MAE, then climate screening improves it further (40.5% reduction relative to nearest distance overall). Relative to distance, 13 targets improved, one worsened and 18 were unchanged. This is an exploratory station-normal agreement test. Actual snowfall normals are not independent ground truth for town-wide snow; 42/48 are provisional, candidate locations are geographically clustered and the inventory is limited to previously sampled candidates. The four-standard-target comparison does not show incremental climate improvement beyond elevation. January conditions are a proxy for the full snowfall season; station corrections, data coverage, relocation, lake effect, terrain and storm patterns can still matter. PRISM may incorporate some of the same station observations. Do not extrapolate the percentage improvement nationwide or tune cutoffs on these same cases.

A secondary calculation from the printed individual predictions shows why abstention matters:

| Screening group | Targets | Distance-only MAE (in) |
| --- | ---: | ---: |
| Pass elevation and climate | 32 | 29.13 |
| Pass elevation, fail climate | 11 | 42.49 |
| Fail elevation | 5 | 89.18 |

The screening identifies harder cases in addition to improving common-target estimates. A fallback to elevation/distance alone would provide more answers but not necessarily defensible ones. For example, the 11 elevation-only cases have 50.25 in MAE under the elevation rule (worse than distance for this subset). Do not automatically publish those estimates just because no better observation exists.

### Provisional Phase 1 decision and next steps

1. Use bulk NOAA normal inventories for US station discovery; prefer a representative observed normal, standard when suitable, otherwise a clearly labeled provisional normal. Geographic/climatic fit and observation quality are separate evidence dimensions, not interchangeable.
2. For snowfall-station selection use proximity, elevation, winter climate, terrain context and observation quality. Keep candidates and rejection reasons. Use same-period PRISM seasonal/monthly climate as appropriate and hold out other regions/stations to evaluate rules. Keep actual thresholds and any multi-station blend open. No automatic nearest-station fallback if representativeness fails.
3. A defensible station-derived climatology or validated meteorological fresh-snow model is a candidate fallback, not yet approved; do not convert incomplete data, snow depth or SWE directly to annual fresh snowfall without evidence. If no representative observation or validated estimate exists, display unknown. Roslyn is a priority fallback/regression case.
4. Expand the pilot using additional standard-quality records and independent regions, evaluate monthly/seasonal climate similarity (including shoulder seasons), audit actual reference years and coverage; compare future alternatives on common matched targets and report coverage as well as bias, MAE and RMSE. For January 4, present this as evidence for the architecture, not a completed national model.

### Reproducibility and script ownership

Experiments were run locally by the user on 2026-12-30; these records summarize the console results, not an independent rerun. The snow-specific scripts were initially in `early-testing/geography`. Proposed home is `early-testing/climate/snowfall/`:
- `test_noaa_snow_coverage.py`: statewide annual snowfall station proximity; writes `cache/noaa/washington_snow_station_coverage.csv`.
- `compare_snow_station_climate.py`: shared January raster sampling at towns/stations; writes `cache/prism/us_test_snow_station_climate_january.json`.
- `test_snow_station_selection.py`: leave-one-station-out comparison; writes `cache/prism/us_test_snow_station_selection.json`.
- Review `test_ghcn_snow_coverage.py` for the same snowfall folder (check path dependencies first). Keep general NOAA registry/acquisition helpers reusable across climate variables; keep geographic discovery, boundary association, population centers, elevation and coordinate-effect tests in geography.

From climate/snowfall, change the early-testing import bootstrap from `Path(__file__).resolve().parents[1]` to `parents[2]`. Shared paths and provider-specific caches remain in their existing central directories; do not move rasters/JSON with the scripts. Re-run after moving to verify cached results are unchanged. This is a recommended organization; no local repository files were moved by this documentation update.

## 16. US snowfall model fallback and Phase 1 design — 2026-12-30

### Decision summary for January 4

Use Phase 0 population geography to define the climate target, then select data and methods separately by variable and region. For CONUS temperature and total precipitation, PRISM remains the initial primary (section 14). For fresh snowfall, first seek a representative quality-audited NOAA observed normal (section 15), or a defensible derived station climatology. When no representative station exists, consider a validated regional model; a validated global model is a lower-priority alternative. If no suitable method exists, return unavailable, not zero. No production fallback model has yet passed validation.

Separate modeled snowfall into precipitation amount, precipitation phase (fraction solid), and conversion from snow water equivalent (SWE) to fresh snowfall depth. These modules must be independently testable. ERA5 humidity, wind and surface pressure are provisional atmospheric inputs, not a final approved combination with PRISM. Historically derived, potentially regional/seasonal snow-to-liquid ratios (SLRs) are a research candidate. Do not choose an annual, monthly or existing variable SLR based solely on its fit to the three 2020 station-years below.

### Experimental method and time contract

Three station locations deliberately span different regimes: Fargo airport (cold continental, USW00014914, 46.9253, -96.8111), Boca (Sierra mountain valley, USC00040931, 39.3886, -120.0936), and Marquette inland/elevated station (lake-effect region, USW00094850, 46.5311, -87.5483). These are station coordinates for reference testing, not necessarily the population center or preferred town station. All three had 366/366 accepted 2020 GHCN-Daily PRCP, SNOW, TMIN and TMAX days in the comparison. Daily parser excludes missing sentinel, nonblank quality flags and P measurement flags; validate accumulated/multi-day flags and historical station observation-window metadata before production. TMIN/TMAX midpoint is an approximate daily reference, not an identical definition to hourly mean.

- ERA5 via Open-Meteo historical API (explicit model ERA5, UTC, requested station elevation; preserve returned grid coordinates/elevation). Fetch hourly temperature, RH, surface pressure, 10 m wind, precipitation and provider-reported snowfall. Full 2020 padded cache contains 8,808 hourly records (2019-12-31 through 2020-12-31 inclusive). Provider snowfall in cm is converted to mm; it is model-derived, not observed fresh snow.
- PRISM Data Explorer daily ppt and tmean, 800 m, AN91d, no grid interpolation, station coordinates, 2020-01-01 to 2020-12-31, SI units (mm, degrees C). Metadata declares a 24-hour day ending at 12 UTC on the displayed date. In research, explicitly retrieve before downloading a newly requested series; verify variable, coordinates, date range, resolution, interpolation, units, duplicate dates and expected coverage. Manual exports are a research access path, not a proven bulk production retrieval mechanism.
- Align ERA5 daily atmospheric samples to the half-open 24-hour PRISM interval; hourly accumulated precipitation/snow is end-labeled, so sum the 24 hourly endpoints (start excluded, end included). For hourly phase use atmospheric sample at the beginning of each precipitation interval in this experiment. Confirm each adapter's time convention from metadata. RH raw percent is divided by 100 exactly once for the shared model; a prior displayed RH diagnostic had an extra factor of 100, not a model-input error.
- Initial shared model: wet-bulb transition, snow fraction clamp((1 - Tw)/2, 0, 1), with Tw in °C; SWE = precipitation × solid fraction. Existing density model clamps (109 + 6 × air temperature in °C + 26 × sqrt(wind in m/s)) to 50–450 kg/m³, SLR = 1000 / density, fresh snowfall = SWE × SLR. Distinguish experimental coefficients from validated physics. Preserve all intermediate SWE, phase and SLR values in diagnostics.
- Compare identical accepted days and report snowfall in inches (mm / 25.4), annual bias and daily MAE. All annual errors below are prediction minus observed; MAE averages absolute daily depth errors. When changing only one variable, retain others unchanged; explicitly label an inconsistent atmospheric combination as a sensitivity test rather than a production input set.

### Importance of precipitation and observation time alignment

Fargo January 2020: observed 8.50 in snow and 0.63 in precipitation; ERA5 precipitation 0.77 in, PRISM 0.62 in. With PRISM 12 UTC window, model snowfall: native provider 5.93 in (daily MAE 0.285 in), ERA5 RR + original model 7.71 (0.274), PRISM RR + model 7.18 (0.226), and station RR + model 8.74 (0.118). January 30 illustrates missed/misaligned precipitation: GHCN 2.0 mm, ERA5 0.0 mm, original model using station RR produces 15.93 mm snow vs observed approximately 36 mm on the reported date.

The apparent major April failure was partly a time-contract issue. On April 2, PRISM-ending-12-UTC atmospheric daily mean was +6.53°C, ERA5 RR 12.3 mm, while GHCN reported 24.9 mm RR and 122 mm snow; station-RR model returned zero snow. Aligning to the Fargo local-standard calendar day gives -3.09°C, ERA5 RR 24.6 mm and station-RR modeled snow 168.09 mm. Over the common 365 dates (last day not available under the alternate cached window), station-RR modeled bias improved from -6.64 to -2.22 in and MAE from 0.047 to 0.035 in. This is strong diagnostic evidence for investigating observation windows, not proof that all GHCN stations use the Fargo window. Audit each station, element, source and historical period, especially cooperating observers whose reporting days may differ. Annual totals can conceal day shifts; verify both daily agreement and longer event windows.

### Original-model 2020 station-year comparison (366 matched days each)

All RR and snowfall totals are inches; each modeled snowfall cell gives annual total / daily MAE in inches. All original-formula estimates used ERA5 atmospheric inputs and the indicated RR source. The reference daily labels were retained under the initial PRISM 12 UTC alignment, so residual station-window mismatch is a limitation.

| Station | Observed RR | ERA5 RR | PRISM RR | Observed snow | Native ERA5 snow | ERA5 RR + model | PRISM RR + model | Station RR + model |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fargo | 19.41 | 21.56 | 20.69 | 32.52 | 23.87 / 0.120 | 26.31 / 0.124 | 31.09 / 0.125 | 25.88 / 0.047 |
| Boca | 13.90 | 13.32 | 13.26 | 92.24 | 21.39 / 0.208 | 30.26 / 0.201 | 27.15 / 0.187 | 27.03 / 0.183 |
| Marquette | 45.80 | 34.41 | 40.24 | 185.00 | 62.92 / 0.426 | 67.69 / 0.441 | 80.56 / 0.426 | 94.00 / 0.298 |

Station precipitation alone could not resolve Boca or Marquette underestimation. Boca March observed 53.50 in vs station-input model 15.01 in; measured RR 3.90 in vs estimated SWE 2.29 in. Marquette January observed 51.57 in vs station-input model 25.49 in, even with all 3.19 in measured precipitation modeled as snow; February observed 27.80 vs 10.97 in, all 1.35 in RR modeled as snow. This shows both phase and density (and possible gauge/observational biases) matter. A blanket fixed ratio of 7, 10, 15 or 20:1 was not consistent across sites. Fargo PRISM-input biases across these ratios were -18.5%, +16.4%, +74.6%, +132.7%; Boca -68.4%, -54.8%, -32.2%, -9.6%; Marquette -57.3%, -39.0%, -8.5%, +22.0%. Do not adopt a global fixed ratio.

### Historical SLR training: 1991–2019, validation 2020

Derive apparent station SLRs using GHCN-Daily PRCP, SNOW, TMAX at the same station over the 29 calendar years, excluding 2020. Reject missing, quality-flagged, P and A measurement flags and negative PRCP/SNOW. Select days with TMAX ≤ 0°C, PRCP ≥ 1 mm and SNOW > 0. Aggregate precipitation-weighted SLR = sum(fresh snow mm) / sum(precip mm); retain median daily ratio, event count, and distinct years separately. This is a deliberately conservative sample of cold snowfall days, not a physical measurement of snow density or representative of every wet/mixed-phase event; gauge undercatch, differing accumulation windows and measurement methods can affect ratios. Published regional SLR climatology is a useful comparison (Baxter, Graves and Moore, 2005, *A Climatology of Snow-to-Liquid Ratio for the Contiguous United States*), not a substitute for validating transfer.

| Station | Eligible days | Years represented / 29 | Weighted SLR | Median daily SLR |
| --- | ---: | ---: | ---: | ---: |
| Fargo | 433 | 29 | 13.93 | 13.37 |
| Boca | 70 | 24 | 13.58 | 13.91 |
| Marquette | 1,160 | 29 | 16.30 | 18.67 |

Keeping ERA5 atmospheric inputs and applying the station's historical annual ratio to modeled SWE gives:

| Station | Observed snow (in) | ERA5 RR snow / MAE | PRISM RR snow / MAE | Station RR snow / MAE |
| --- | ---: | ---: | ---: | ---: |
| Fargo | 32.52 | 45.93 / 0.174 | 52.70 / 0.180 | 37.74 / 0.055 |
| Boca | 92.24 | 61.81 / 0.195 | 56.59 / 0.128 | 56.59 / 0.125 |
| Marquette | 185.00 | 162.25 / 0.588 | 183.94 / 0.542 | 212.41 / 0.335 |

Historical ratios improve annual totals in high-snow regimes but not consistently daily MAE; Fargo overprediction demonstrates that a plausible historical ratio is not enough when estimated phase or precipitation differs. This is temporal holdout at the same stations, not spatial holdout.

### Substitute PRISM temperature, hold other atmospheric inputs fixed

Compare PRISM ppt in every row, then vary only daily temperature source and SLR method. Boca monthly mean temperature reference errors (absolute differences against monthly GHCN midpoint means; 12 months) were approximately 2.30°C ERA5 vs 0.17°C PRISM. ERA5 was warmer in every Boca month; PRISM's largest displayed monthly discrepancy was 0.30°C. March PRISM temperature 1.31°C vs observed midpoint 1.55°C and ERA5 2.19°C; estimated SWE rises from 2.38 to 3.65 in with the PRISM temperature substitution. Historical SLR estimate improves from 32.38 to 49.51 in against observed 53.50. November and December overestimation remains. Substitution holds ERA5 RH, wind and pressure fixed and therefore does not preserve vapor pressure as temperature varies; evaluate physically consistent humidity before deployment.

The annual/seasonal SLR experiment below uses PRISM ppt throughout, 366 common days per station. Each prediction cell is **annual snowfall in inches / signed bias percent / daily MAE in inches**.

| Method | Fargo (observed 32.52 in) | Boca (observed 92.24 in) | Marquette (observed 185.00 in) |
| --- | ---: | ---: | ---: |
| ERA5 TG + original variable SLR | 31.09 / -4.4% / 0.125 | 27.15 / -70.6% / 0.187 | 80.56 / -56.5% / 0.426 |
| PRISM TG + original variable SLR | 32.93 / +1.2% / 0.129 | 51.25 / -44.4% / 0.155 | 91.84 / -50.4% / 0.441 |
| ERA5 TG + historical annual SLR | 52.70 / +62.1% / 0.180 | 56.59 / -38.6% / 0.128 | 183.94 / -0.6% / 0.542 |
| PRISM TG + historical annual SLR | 53.97 / +66.0% / 0.183 | 103.81 / +12.5% / 0.126 | 208.52 / +12.7% / 0.591 |
| PRISM TG + historical monthly SLR | 46.59 / +43.3% / 0.162 | 105.03 / +13.9% / 0.123 | 205.95 / +11.3% / 0.569 |

The monthly rule changes only SLR from the preceding PRISM-TG annual-ratio row. Require ≥10 eligible days from ≥5 distinct training years per month, otherwise fall back to station annual ratio. These thresholds were chosen before running this comparison and are exploratory, not a calibrated production minimum.

| Month | Fargo events / years / monthly weighted SLR | Boca events / years / monthly weighted SLR | Marquette events / years / monthly weighted SLR |
| --- | --- | --- | --- |
| Jan | 100 / 28 / 14.94 | 16 / 10 / 16.84 | 315 / 29 / 18.67 |
| Feb | 94 / 27 / 14.61 | 22 / 12 / 13.65 | 239 / 29 / 16.90 |
| Mar | 58 / 24 / 14.03 | 3 / 3 / 13.14 (fallback) | 149 / 28 / 15.11 |
| Apr | 10 / 8 / 7.19 | 1 / 1 / 8.93 (fallback) | 64 / 21 / 10.87 |
| Oct | 0 / 0 / — (fallback) | 0 / 0 / — (fallback) | 5 / 4 / 10.67 (fallback) |
| Nov | 54 / 21 / 12.87 | 7 / 4 / 14.19 (fallback) | 124 / 29 / 15.00 |
| Dec | 117 / 28 / 14.34 | 21 / 12 / 12.18 | 264 / 29 / 17.86 |

May–September had zero qualifying training days at all three stations under this screen. Zero eligible training events is not zero snowfall. Fargo October 2020 observed 7.95 in despite zero qualifying October events in training; this underscores shoulder-season sampling bias. Fargo April estimated 17.03 in using the annual ratio, 8.80 in using the monthly ratio, vs observed 5.63 in. Monthly ratios reduced daily MAE relative to PRISM TG + annual historical ratio at all three (Fargo 0.183 → 0.162; Boca 0.126 → 0.123; Marquette 0.591 → 0.569) but did not consistently improve annual bias, and the original variable model had lower daily MAE at Fargo and Marquette. No universal winner. Do not select a formula by minimizing these three validation-year errors. Report seasonal/event errors as well as annual totals.

### Phase 1 architecture and production acceptance

1. **Geographic input:** consume Phase 0 representative population location/elevation and identity/snapshot. Keep statistical climate calculations separate from municipal size and metro/cluster definitions.
2. **Standard climate profile:** per-region provider contract with PRISM as initial CONUS temperature and total precipitation primary; regional/global alternatives as previously documented. Store monthly and annual statistics, normals periods, actual coverage, native variable/units, observation window, spatial resolution, sampling method and source/adapter versions. Keep observed change/trend metrics logically separate from normals within Phase 1 (section 17); future projections are a distinct, later capability.
3. **Observed snowfall route:** local bulk NOAA registry (US) and equivalent regional station products. Screen geographic, topographic and full snow-season climatic suitability and quality/coverage independently. Prefer a suitable published normal (standard if comparable; provisional explicitly labeled); consider a defensible independently derived station climatology only with adequate coverage. Store tested alternatives and rejection reasons. An unsuitable station is not a fallback just because it exists.
4. **Modeled snowfall route:** modular RR source, phase estimator, SLR estimator, and daily/monthly/annual aggregation. Use grid temperature/precipitation and compatible atmospheric inputs; test models against independent stations and years, and quantify error by terrain, lake effect, continental/transition regime, elevation, etc. Prefer validated regional methods; consider global models only where regionally validated or clearly qualified. Model availability does not establish reliability. A daily series in a single year does not establish a 30-year normal.
5. **Confidence and downstream use:** persist observation quality, spatial representativeness, time coverage, validation cohort and error estimates, source class (measured/derived/modeled), method version, fallback reason, and uncertainty independently. Apply confidence/coverage thresholds before exposing numbers to filtering and scoring; allow unknown and indicate why. Never equate unknown to zero or treat model and observation as equally certain.
6. **Worker implementation:** shared provider registries and versioned datasets; prepare raw/derived caches once where practical, process in bounded restartable batches, validate and publish atomically, retain last good output if refresh fails. Recompute when geography, source release, reference period, adapter or model changes. Avoid preserving redundant per-place copies of station data.

### Remaining validation (prioritized) — not presentation prerequisites

- Confirm station-specific observation windows and accumulated-precipitation flags, align sources appropriately by variable, audit event totals over time windows where day boundaries are uncertain. Compare independent daily/hourly PRISM or regional inputs and precipitation-time temperature rather than only daily means.
- Reevaluate the phase function and the humidity convention; compare precipitation-hour atmospheric states and physically consistent temperature/humidity input combinations. Evaluate measured or corrected liquid-equivalent precipitation where possible. Gauge undercatch, drift, boards, exposure and other observational errors remain possible explanations, not corrections to apply without evidence.
- Improve historical SLR event selection to include predominantly solid precipitation during marginal/shoulder-season conditions without assigning all mixed rain to snow. Test conditional SLRs and seasonal/regional smoothing/fallback thresholds on training data; use reserved validation regions and independent years. Evaluate data sufficiency and avoid site-specific tuning against the holdout. Compare with regional SLR climatologies.
- Spatial transfer: hide entire stations (and ideally clusters/regions to reduce dependence), derive regional ratios/parameters exclusively from other locations, predict the withheld site's snow. This is essential for fallback cases such as Roslyn where a local observed normal is absent. The section 15 station-normal holdout does not validate transfer of SLRs or physical model parameters.
- Multi-year and independent climate regimes: paired daily/event, seasonal, annual and multi-year normal comparisons; report coverage, signed errors, MAE/RMSE, bias distribution, extreme errors and abstention rates on common targets. Quantify performance by reference observation quality and potential dependence on the training observations in gridded products. Establish acceptable error and confidence criteria before using model outputs in rankings. Validate outside CONUS before extending regional choices.
- No global density formula, blanket bias correction, or threshold calibrated on the three 2020 stations is approved. Preserve robust NOAA/PRISM workflows and move to implementation planning without forcing a numeric snow estimate everywhere.

### Reproducibility and current script organization

User executed the experiments locally on 2026-12-30; this record summarizes the reported console data and uploaded training source, not an independent rerun. The design evidence supports January 4 presentation, not a claim of a completed national snowfall model. The earlier proposed folder in section 15 is superseded for US snow experiments: `early-testing/climate/us/snowfall/` (import bootstrap `parents[3]` to reach early-testing); planned region-first climate folders also include US temps/precip, Scandinavia and global/other later. Current shared snow model remains in `early-testing/climate/snowfall/snow_model.py`; import from US experiments using `from climate.snowfall.snow_model import estimate_snowfall`. Preserve central caches and common paths. Do not move Nordic scripts just for the presentation.

- `test_era5_snow_inputs.py`, `compare_era5_snowfall.py`, `compare_prism_era5_snowfall.py`, `compare_snowfall_station_year.py`: hourly model acquisition/checks, PRISM and GHCN comparison, station-year and sensitivity diagnostics; provider caches under era5, prism and noaa. ERA5 station-year cache: `{STATION}_{YEAR}_hourly_snow_inputs_12utc.json`; PRISM daily manual exports include variable, 800m, year, coordinates in filename. Persist date alignment, units and actual dataset metadata; promote diagnostic outputs to reproducible versioned results for implementation.
- `test_historical_slr.py`: train from NOAA .dly files, output `cache/noaa/us_test_historical_slr_1991-2019.json`; stores per-station years, events, weighted/median SLR, plus per-month event counts, distinct years and weighted/median SLR in monthly dictionary. Keep training period and eligibility settings in payload; use unrounded values for estimation. Monthly experiment requires matched available PRISM tmean files; unchanged sensitivity controls otherwise.
- Source access: [PRISM Data Explorer](https://prism.oregonstate.edu/explorer/), [GHCN-Daily](https://www.ncei.noaa.gov/pub/data/ghcn/daily/), [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api). See earlier sections for bulk NOAA and PRISM normals, Nordic/CHELSA and reference checks.


## 17. Observed climate change and climate variability — Phase 1, 2026-12-30

### Scope decision

Observed climate change belongs in Phase 1 because a place's changing climate is part of its climate profile. Keep three distinct evidence classes: historical climate normals (defined reference period), observed/reanalysis-derived historical change (defined trend interval, source/model and uncertainty), and future scenario-based projections (later work; do not extrapolate a fitted trend as a forecast). Users need seasonal differences, weather patterns and extremes as well as annual averages. The same normalized metrics should support place details and optional filters/scoring, without a user-facing filter triggering additional provider calls. Add metrics to details first where useful; expose search controls based on user need and validated data coverage.

### Picker audit and existing raw input

Picker's [pipeline/era5.py](https://github.com/KathySnider/place-picker/blob/main/pipeline/era5.py) was inspected directly (main, blob bf85445a4c5d7cbdbbf2cfcbcf67ec18bdac29c5). The old source uses Copernicus ERA5 monthly averaged reanalysis 2m temperature and snowfall, northern North America bounding rectangle, 1980–2024 (540 months), 1980–1994 early period and 2015–2024 recent period. Summer is JJA mean of monthly daily-mean air temperatures, not July daily maximum. OLS uses np.polyfit(year, temperature_F, 1) × 10 to report °F/decade. Snowfall is water equivalent, not fresh snow depth. Picker's seasonal mean weights months equally. Its winter same-calendar-year mask combines January/February and December of the same year, despite a comment implying a true DJF season; first winter is only Jan/Feb. It permits a trend with as few as five valid annual values. Cache keyed only to GEOID means changed geographic coordinates or source/method may not trigger recalculation. No assertion that the regression conversion itself is defective.

User confirmed the Picker raw files: data/raw/era5_monthly.nc (33,541,599 bytes), era5_t2m.nc (24,532,727), era5_sf.nc (9,003,442); derived data/processed/era5_cache.parquet (81,727 bytes) and era5_cache_meta.json (218 bytes, updated 2026-06-27, same reference periods). Vancouver GEOID 5374060 was absent from the partial approximately 15,000-place derived cache; compute from original grid rather than assume no data. Reuse raw assets as research inputs, not Picker's geographic cache as Probe's authoritative dataset.

For Probe use actual month lengths (calendar aware), true DJF with December of preceding year, only complete seasons for this pilot, and audited valid-year/time coverage. Winter 1980 is excluded because December 1979 is unavailable, leaving 44 winter seasons 1981–2024 (14 winters in early comparison); 45 years for JJA and annual. In production define acceptable coverage and explicit missing values. Store canonical °C and mm, convert absolute temperatures to °F with offset but temperature differences/slopes by ×1.8 only. Distinguish a least-squares slope from change between period averages. Preserve yearly/seasonal trajectories, unrounded statistics, period metadata and uncertainty (not yet estimated in pilot); evaluate serial dependence and trend robustness to time interval, station/grid changes and natural variability before publishing confidence or fitness for scoring.

### Vancouver population-point pilot, 1980–2024

Use 45.633668, -122.574694 (Phase 0 boundary population center), not a municipal centroid or hypothetical resident address. Existing ERA5 t2m file shape (540,105,261), nearest grid center 45.75,-122.5, approximately 14 km from requested point; source units Kelvin. First month Jan 1980, last Dec 2024. PRISM Data Explorer 800 m AN91m, no interpolation, requested coordinates rounded to 45.6337,-122.5747, grid elevation 75 m, monthly series, Celsius and mm; source day metadata 12 UTC. Two user-provided files:
- PRISM_tmean_Unlikely_to_change_800m_198001_202412_45.6337_-122.5747.csv
- PRISM_ppt_tmin_tmean_tmax_tdmean_Unlikely_to_change_800m_198001_202412_45.6337_-122.5747.csv (five variables in one request: ppt, tmin, tmean, tmax, tdmean).
Both contained all 540 unique monthly timestamps; five-variable file checked finite values and nonnegative precipitation. Retrieve Time Series before downloading changed selections. Manual export is experimental access only; bulk production historical access remains to validate. User ran ERA5 locally; PRISM computations performed from uploaded CSVs. Compare same reference periods, weighted monthly temperature means and annual regression; neither source is treated as independent ground truth.

| Metric | ERA5 1980–94 (°F) | ERA5 2015–24 (°F) | ERA5 trend (°F/dec) | PRISM 1980–94 (°F) | PRISM 2015–24 (°F) | PRISM trend (°F/dec) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Annual mean | 51.25 | 53.06 | +0.474 | 52.48 | 53.53 | +0.232 |
| JJA mean | 63.54 | 66.66 | +0.821 | 64.35 | 66.96 | +0.681 |
| JJA mean, Picker equal-month method | 63.50 | 66.61 | +0.819 | 64.31 | 66.92 | +0.679 |
| July mean | 64.64 | 68.26 | +1.003 | 65.54 | 68.40 | +0.782 |
| True DJF mean | 38.85 | 40.69 | +0.380 | 40.48 | 41.29 | +0.042 |

Both sources indicate substantially stronger summer than winter warming at the comparison point. Equal-month vs days-weighted JJA is a small difference here. The user corrected an initial recollection of >7°F/decade to >0.7°F/decade; the experiment is consistent with the latter magnitude for summer temperatures. ERA5 and PRISM interannual changes agree qualitatively but trend differences are important, especially DJF. Resolution, elevation, effective sampling location, sources and observational/model biases may differ. This is one city and one interval without a statistical uncertainty analysis, not a national warming-rate ranking or formal attribution. Investigate a comparable coast-to-inland transect (Long Beach WA, Astoria OR, Longview WA, Vancouver WA, Hood River OR, The Dalles OR) as optional future research; distance from ocean alone cannot explain trends.

### Multiple variables per request: what seasonal averages reveal

PRISM results below use the same point, period, calendar weighting and OLS. Values are °F except precipitation (inches) and trend units per decade. Precipitation is total liquid-equivalent supply including snow, not rain-only, and is summed over months, not averaged. DJF uses true cross-year seasons.

| Season / metric | 1980–94 mean | 2015–24 mean | Change | Trend / decade |
| --- | ---: | ---: | ---: | ---: |
| Annual tmin | 42.71 | 43.84 | +1.13 | +0.264 |
| Annual tmean | 52.48 | 53.53 | +1.05 | +0.232 |
| Annual tmax | 62.25 | 63.21 | +0.96 | +0.202 |
| Annual dewpoint | 43.55 | 44.01 | +0.46 | +0.070 |
| Annual ppt | 42.73 | 44.17 | +1.44 | -0.249 |
| JJA tmin | 52.52 | 54.28 | +1.76 | +0.486 |
| JJA tmean | 64.35 | 66.96 | +2.62 | +0.681 |
| JJA tmax | 76.18 | 79.64 | +3.46 | +0.870 |
| JJA dewpoint | 52.18 | 52.36 | +0.18 | +0.045 |
| JJA ppt | 3.95 | 2.61 | -1.33 | -0.406 |
| July tmin | 53.58 | 55.36 | +1.79 | +0.477 |
| July tmean | 65.54 | 68.40 | +2.86 | +0.782 |
| July tmax | 77.49 | 81.36 | +3.86 | +1.083 |
| July dewpoint | 52.89 | 53.26 | +0.37 | +0.084 |
| July ppt | 0.91 | 0.26 | -0.65 | -0.195 |
| DJF tmin | 33.47 | 34.99 | +1.52 | +0.231 |
| DJF tmean | 40.48 | 41.29 | +0.81 | +0.042 |
| DJF tmax | 47.46 | 47.58 | +0.12 | -0.137 |
| DJF dewpoint | 34.28 | 35.91 | +1.63 | +0.297 |
| DJF ppt | 16.44 | 18.63 | +2.19 | -0.003 |
| Jan tmin | 33.09 | 35.19 | +2.09 | +0.487 |

These are derived from monthly data. Monthly maximum/minimum temperature variables are means of daily maxima/minima, not absolute monthly extremes; monthly dewpoint is a moisture indicator, not relative humidity or personal heat-stress exposure. JJA daily highs warmed faster than daily lows with little mean summer dewpoint change, consistent with user's experience of warmer, not necessarily more humid, summers. January nighttime mean near freezing increased about 2°F, potentially relevant to precipitation phase, snow retention and fewer freezing nights; monthly data cannot prove a snowfall trend. Historical recollections are hypotheses, not instrument observations. Reuse ERA5 sf for SWE trend comparison after validating time/accumulation metadata and independently check NOAA fresh snow observations if coverage permits. Do not report a fresh snowfall trend from SWE alone.

| Month / season | Baseline ppt (in) | Recent ppt (in) | Change |
| --- | ---: | ---: | ---: |
| May | 2.60 | 2.27 | -12.5% |
| Jun | 2.29 | 1.87 | -18.2% |
| Jul | 0.91 | 0.26 | -71.8% |
| Aug | 0.75 | 0.48 | -35.4% |
| Sep | 1.68 | 2.09 | +24.7% |
| Oct | 3.10 | 4.12 | +32.6% |
| Jun–Sep | 5.63 | 4.71 | -16.3% |

Summer drying (JJA ppt -34% by period comparison) can coexist with greater rain in autumn and relatively stable annual total. Annual period change (+1.44 in) differs in sign from the OLS annual precipitation slope (-0.249 in/dec); do not present one as a substitute for the other or imply statistical significance. Monthly totals cannot reveal the length of rain-free sequences or within-month event timing. User described long summer dry spells in Vancouver and heavy episodic rainfall/flooding in Phoenix; those experiences motivate daily pattern and extreme metrics, not a conclusion about actual flood hazard.

### Phase 1 metric catalog and details/search contract

Use a common metric definition registry; name, variable, units, evidence class, grain, aggregation, period/season definition, threshold definition, valid coverage policy, algorithm/version and interpretation. Store metric values linked to representative geographic snapshot, source/spatial sample, input versions, period, quality flags/uncertainty and evidence source. Retain baseline/recent values and period bounds, valid-year counts, trend slope and interval, trend uncertainty and method, annual/seasonal series (or derivation reference); do not encode fixed years in field/column names. Support details and filtering/scoring via the same normalized calculated records. Do not make a provider call on opening a place page. Distinguish climate normals from period averages, observations from estimates, weather hazard proxies from hazard assessment, and historical slope from future projection. Render unavailable data as unknown with a reason.

| Metric family | Initial or proposed metrics | Input and status |
| --- | --- | --- |
| Historical climate | Annual/monthly temperature min/mean/max, ppt, observed/model snow (with provenance) | Phase 1 core; regional source selection and validation in sections 14–16 |
| Observed change | Annual, JJA, DJF and monthly mean/min/max temperature and dewpoint trends; seasonal/annual ppt trends; comparable earlier/recent means | Phase 1 core; monthly Vancouver proof of concept, wider comparative validation pending |
| Heat/cold extremes | Counts of days ≥90°F (and optional other user-relevant thresholds), warm nighttime counts, freezing days/nights, annual extreme temperatures, trends | Daily Tmin/Tmax required; specify exact threshold and calendar, validation pending |
| Precipitation frequency | Wet/dry days, typical seasonal dry spells, longest consecutive dry spell per year, 30/60/90-day dry spell frequency and trends | Daily ppt required; use documented threshold/trace policy; consider standard CDD definition, handle spells spanning year boundaries and missing days; not calculated yet |
| Intensity | Heavy precipitation day counts, max 1-day and rolling 5-day totals (Rx1day/Rx5day), trends | Daily ppt required; standard index definitions, coverage and window handling to validate |
| Snow change | Separate fresh snowfall depth, model snowfall SWE, ground depth/snow-cover duration; trends in reliable evidence | ERA5 SWE and NOAA historical validation planned; no universal fresh snow fallback yet |
| Future climate | Scenario-specific projected changes with uncertainty and model ensemble | Later capability; do not serve historical linear extrapolation as projection |

Expose temperature, moisture, precipitation pattern and snow trend details with source, reference periods, quality and plain-language distinctions. Let users choose which supported criteria affect results; do not make all metrics mandatory ranking penalties. A dry-spell metric may help users evaluate gardens or water needs; rainfall extremes alone are not flood risk (terrain, drainage, soil, land cover and exposure also matter). Climate extremes should be supported by appropriate validated daily records, not inferred from monthly means.

### Acquisition, processing, storage and update contract

**Decision:** maximize relevant variables per authorized provider request and favor dataset-level/bulk ingestion and batched reusable extraction. Avoid repeated calls for each place or UI metric. Keep useful historical inputs so new analyses need not refetch existing data. Do not retain every unrelated global cell or variable indiscriminately; respect storage, license, service limits and actual data needs. Relevant variables for the climate stage include temperature min/mean/max, ppt, dewpoint/humidity (or vapor pressure), pressure, wind, and available snowfall/SWE/depth; evaluate others as useful. Obtain native daily records when daily extremes are required and monthly records for lower-storage long climatologies where sufficient; avoid using daily data when a trustworthy monthly aggregate suffices, but preserve daily inputs for the metrics that need them. Store or extract shared cells for multiple places; separate request bundles per region/provider/variable/time where needed. Do not materialize redundant per-place copies of the same source dataset.

1. **Provider acquisition:** versioned inventory/release, native variable, grid/point ID and resolution, native dates/time bounds, selected cells, units, missing/quality flags; retain validated historical extracts and optional original regional bulk archives according to retention cost and recoverability. Batch multiple useful variables/times/locations when offered; retry only missing/invalid subsets. Record request state and response provenance; fetch asynchronously in workers.
2. **Reusable source cache:** coverage keyed by provider/dataset/release, spatial sample (grid cell + grid version, or source station/location version, or exact position/elevation/interpolation where needed), variable, time grain/window and interval. If different towns sample identical cell and method, share series. Track missing/invalid portions at appropriate granularity; distinguish requested/available/validated. Preserve historic geography association separately, never use GEOID alone as sole cache key. For point products with coordinate-specific adjustment, do not incorrectly merge different queries by nominal cell.
3. **Restartable analysis:** independently versioned metric definitions and derived outputs. Dependencies identify needed raw source series and coverage; compute from cache if already present. Store fit/trend period, baseline/recent bounds, algorithm and input versions, validation/uncertainty. Use idempotent jobs, staged validation and atomic publishing; preserve last valid release on failures. Recompute only affected dependent metrics for a formula, normal period or geography/method change. No table wipes as an update mechanism.
4. **Retention:** long-term historical climate samples, provenance and versioned geography history; derived metrics are recomputable and versioned (retain valuable comparison snapshots as appropriate); delete temporary extracts after successful validation when reproducible; selectively retain bulky originals if expensive or impossible to reacquire, otherwise validated core regional/point extracts and archival metadata suffice. Decide detailed partition/format/retention policy based on data volume and reproducibility, not an assumption of unlimited storage. Maintain selective deletion when unused variables have been established and recreation is practical.
5. **User access:** details page and search read the same published derived metrics; when adding a user criterion, check existing metrics then derive from cached inputs; retrieve only missing input coverage, not the whole history. UI separates historical normal, departures/trends, daily patterns/extremes and future projections; show provider, period, missing data, uncertainty and whether observed/reanalysis/modeled.

| Change | Required operation |
| --- | --- |
| New dry-spell/extreme metric | Recompute from validated cached daily data (fetch only absent daily coverage) |
| Change SLR model or period | Reprocess cached required atmospheric/precipitation or station series; version derived records |
| Correct representative coordinates | Resolve new target and reuse cached matching cells/series if present; fetch new spatial coverage only as necessary |
| Add provider variable | Acquire missing variable/time/space coverage and calculate new dependent metrics |
| Updated dataset release | Acquire changed/missing portions as identifiable, stage and validate new release; preserve provenance and old published data until superseded |
| New filter/details field | Consume existing derived metrics or compute required missing metric; no interactive per-town provider calls |

### Next steps and open evidence

- Verify ERA5 sf native units/accumulation/time coordinates from existing raw file and compare matched Vancouver SWE trend against historical NOAA snow observations if suitable; no result yet.
- Run PRISM vs ERA5 matched-period temperature changes at multiple representative regions and station reference series with sufficient continuity. Quantify trend sensitivity to coordinates, dataset version, analysis period, day weighting, uncertainty and coverage, avoiding false precision or unsupported rankings. Consider PRISM at ERA5 center as a spatial sensitivity test, not an interchangeable domain.
- Pilot daily PRISM/NOAA temperature and precipitation on Vancouver (dry spell, heat frequency, precipitation intensity) with standardized definitions and threshold/trace/missing handling. Daily metrics have not been computed from the monthly CSVs.
- As a snowfall provenance reminder, BestPlaces reports Roslyn 84.2 in/year, but its station/method/reference period were not disclosed in the public documentation reviewed. NOAA Cle Elum and Easton records are incomplete, nearest published Leavenworth normal 80.2 in P/14 is not suitably representative. Treat 84.2 only as an external comparison target, not a validated observation or an estimate to force-fit. No production Roslyn snowfall normal established. [BestPlaces climate comparison](https://www.bestplaces.net/climate/?c1=55360055&c2=55359635).
- Repository organization preference: design documents belong in docs/; research spreadsheets remain with early-testing research materials rather than design documentation. No local repository moves performed in this update. Continue using the shared cache and common regional provider implementations.

