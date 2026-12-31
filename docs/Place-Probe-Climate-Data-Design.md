# Place Probe — Climate Data Design and Decision Log

**Initial record:** 2026-12-26  
**Updated:** 2026-12-26 (Norway and CHELSA inventory tests)  
**Status:** Coordinate-first design agreed in discussion; implementation and source validation pending.  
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
- Final scoring weights, distance limits, elevation tolerances, multi-station blending and completeness thresholds are open design/validation decisions, not production defaults established here.

## 4. Source access and geographic selection

| Source | Geographic access / station lookup | Candidate role |
| --- | --- | --- |
| CHELSA daily | Raster sampling at coordinates | Precipitation and snow-model inputs; temperature still requires comparative validation |
| ERA5 / ERA5-Land | Grid selection by lat/lon | Atmospheric variables, SWE and modeled snow comparison; observed snowfall discrepancies |
| PRISM | Raster sampling | CONUS precipitation comparison |
| Daymet | Point/grid | North America temperature, precipitation and SWE comparison |
| seNorge | NVE GTS API: WGS84 lon/lat -> EPSG:25833 UTM 33N x/y; sample 1 km cells | Promising regional modeled fresh snow and depth; provisional precipitation candidate |
| NOAA GHCN-Daily | Station coordinate inventory, then native station ID | Fresh snow and depth where available |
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
| FMI Finland | Daily WFS XML; use fmisid rather than accent-sensitive names; snow depth cm; rrday mm with -1 no precipitation, 0 trace (<0.1 mm), NaN missing. Multiple timestamps with NaN for unrelated variables; group by variable/time, retain valid observations, don't count these as duplicate days. Permanent cover definition longest period >=1 cm. |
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
