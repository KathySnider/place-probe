# Phase 0 — Geographic Discovery and Population Geography

**Project:** Place Probe  
**Status:** Initial design approved in discussion; experimental components tested; production implementation pending  
**Initial date:** 2026-12-20  
**Updated:** 2026-12-29 (Washington bulk ingestion, habitation screening, Census boundary matching and residential-center validation)  
**Scope:** Geographic foundation and shared place inventory for Place Probe

## 1. Purpose and scope

Build a geographic foundation that identifies named communities worldwide, determines the actual populated areas associated with them, and preserves residential population geography for subsequent data collection and user-defined filtering.

The original Place Picker implementation revealed that administrative place boundaries and designated center coordinates often do not represent either the actual town center or where its residents live. This can lead to incorrect climate values, missing amenities, inappropriate population figures, and false exclusions from search results.

The new project is deliberately separate from Place Picker. No changes to the existing project's database, repository, worker threads or user interface are required by this design.

Phase 0 establishes:

- A worldwide, country-independent system of geographic identity, using project-owned identifiers.
- Verified named town centers for future walkability analysis.
- Populated areas with explicit cell membership, residential population distributions, density and population-weighted centers.
- Settlement classification and metropolitan relationships.
- An administrative process for handling uncertain matches.
- Versioned, incremental collection and refresh of the data without relying on political boundaries.
- A bulk regional OSM inventory and reusable current features for downstream walkability/amenity analysis; collect Census administrative population and relevant demographic source records during regional ingestion where available.

Phase 0 does **not** implement Phase 1 climate calculations or Phase 2 residential walkability/accessibility calculations, scoring or user-facing search. It creates the necessary inputs for those later features and collects foundational administrative population and demographic records from Census or national equivalents as part of shared acquisition. Demographic interpretation and additional socioeconomic integrations remain a separate domain. Keep administrative population distinct from GHSL settlement population; retain both where available. Place-discovery is a candidate-generation tool, not a substitute for investigating a community in person.

## 2. Fundamental decisions

1. **Discover named communities first.** OpenStreetMap (OSM) is the initial source of place identity. Do not treat every population cluster as a town.
2. **Separate named town identity from settlement geography.** A populated area can contain one or more named communities, or none. A town has a single primary populated-area reference in the initial model. The primary relation does not imply political inclusion.
3. **Preserve both kinds of location.** OSM town-center coordinates describe a perceived community center. Population cells describe where people are estimated to live. A population-weighted center is useful as a summary, not as a replacement for the distribution.
4. **Retain physical settlement and administrative boundaries independently.** Adjacent communities may form one populated area despite separate governments. Use a verified administrative/reporting boundary where appropriate to calculate a town-specific residential center; retain the physical settlement for urban-context filtering. A municipality may contain disconnected settlements (Valdez); retain their distinct geography and do not automatically use a municipality-wide centroid as the main town location. Do not expand a physical area merely to reproduce a Census population total.
5. **One cell, at most one owner per compatible geographic snapshot.** Enforce this in the database, not merely in matching code. Unknown or unclaimed cells can exist without an assignment.
6. **Reuse existing geographic information without conflating town locations.** A town associated with a valid area can reuse its native population cells and settlement/metro facts. Compute town-specific residential centers and downstream climate values when administrative or residential extents differ. Reuse a climate result only when its sampling location/footprint, source, period and method actually match.
7. **Retain necessary source and derived data selectively.** Retain required population cells, dataset versions, coordinates, resolution, land fractions, settlement classes, assignment method and relevant evidence. Bulk raw files and redundant intermediates need not be permanent. Apply the retention policies in section 6. Density is descriptive, not a value judgment.
8. **Unknown is not zero.** NoData, failed queries, absent classifications, estimated population zero, unassigned cells and unresolved town identities are distinct states.
9. **Resolve geography before town-specific downstream fetches and publication.** Do not calculate or attach unverified town-level climate, walkability or demographics to unresolved towns. Shared regional ingestion may collect OSM features and Census records before resolving individual towns; associate them only with verified identities and compatible reporting geographies.
10. **Do not filter towns during discovery based on one user's preferences.** Population size, urban/rural status, metro membership, density and future criteria are selectable search filters or weights, not reasons to discard a valid town.
11. **Use global geographic sources as the primary foundation.** Country-specific sources such as the US Census supply official administrative population, boundary geometry, metropolitan membership and regional demographics, housing, income and validation; their designated anchor is not authoritative for habitation or downtown location. Use national boundary data when available to improve settlement identity and town-specific weighting.
12. **Incremental processing and historical retention.** Materialize cells as regions are discovered and refreshed; do not ingest the world's 100m raster into PostgreSQL up front.

## 3. Data sources and coordinate systems

| Source | Responsibility | Important limitations |
| --- | --- | --- |
| [OpenStreetMap](https://www.openstreetmap.org/) | Named places, place types, center nodes, optional boundaries, alternative names and external references | Not every named place has a verifiable boundary; nodes and relation/way IDs are distinct; completeness varies. |
| [GHS-POP R2023A](https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php) | Estimated resident population grid; 100m equal-area cells for detailed distribution and 1km cells for comparisons | Model estimates, not exact resident counts; geographic scope, vintage and estimation method matter; fractional values are meaningful. |
| [GHS-SMOD R2023A](https://human-settlement.emergency.copernicus.eu/ghs_smod2023.php) | Settlement class on a 1km equal-area raster | Classified cells do not provide a ready-made named-town ID; rural clusters can omit legitimate small towns. |
| [GHS-LAND R2022A](https://human-settlement.emergency.copernicus.eu/) | Estimated permanent land area per cell; density denominators and optional water constraints | Land fraction and surface classification are not a guarantee of pedestrian or road connectivity. |
| [GHS-FUA](https://human-settlement.emergency.copernicus.eu/ghs_fua.php) | Modeled functional urban areas and metro membership | The tested R2019A product represents 2015 conditions; not proof of current commuting behavior. Absence from the layer does not prove independence. |
| [GeoNames](https://www.geonames.org/) | Corroborating names, place locations and alternative identification | Place types may be less specific; do not silently match the nearest name. Provider priority is an implementation decision, not an absolute reliability ranking. |
| [US Census](https://www.census.gov/) and future country-specific sources | Official place IDs, administrative population, [TIGER/Line](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.2020.html) place boundaries, metro membership and demographic data | Administrative populations and anchors can differ greatly from physical settlements; CDPs are statistical places, and boundary/measurement vintages must be recorded. |
| [WorldPop](https://www.worldpop.org/) | Optional independent-model comparison for population geography | Estimates can differ greatly from GHS-POP, and the two products are not necessarily independent of underlying census information. |

### Coordinate rules

- Perform GHS-SMOD connectivity and GHS-POP membership in their original World Mollweide equal-area grid (ESRI:54009), using the native geotransform, grid indices and product resolution.
- Convert OSM WGS84 (EPSG:4326) coordinates into the appropriate grid CRS for point-to-cell lookup. Convert derived centers or polygons back to WGS84 for display and other providers.
- Do not assume that the WGS84 30-arc-second SMOD or 3-arc-second POP product retains exactly the same cell classifications/connectivity at a town-center point. Valdez demonstrated this difference.
- Mollweide preserves area, not local distance. Use geodesic distance or an appropriate local metric projection where physical distances matter; grid-distance heuristics must be labeled as such.
- Distinguish permanent land area, geometric cell area and occupied area. A native 100m square cell is 10,000 m² geometrically, but can contain less permanent land.
- Preserve exact native cell identifiers across adjacent reads of the same raster. Local row/column indices of a cropped window are not globally unique: calculate original full-raster grid indices.

### GHS-SMOD categories used in discovery

| Code | Meaning |
| --- | --- |
| 10 | Water |
| 11 | Very low-density rural |
| 12 | Low-density rural |
| 13 | Rural cluster |
| 21 | Suburban/peri-urban |
| 22 | Semi-dense urban cluster |
| 23 | Dense urban cluster |
| 30 | Urban center |

GHS-SMOD uses both density and total cluster population thresholds. A rural cluster requires contiguous qualifying cells with density of at least 300 residents/km² of permanent land and a combined qualifying population of at least 500 (see the official methodology). This definition explains why some real small towns are not recognized.

**Initial working grouping:** Connected class-13 cells form rural candidates; connected 21/22/23/30 cells form broader urban candidates. Eight-neighbor connectivity is the initial tested grouping for these masks. This is a project-level reconstruction of settlement areas from a classification raster, not a guarantee of exact identity with every official GHSL spatial entity. Preserve original classes; do not conflate rural and urban clusters solely because their boundaries touch. Test alternative connectivity and higher-level grouping explicitly.

## 4. Conceptual data model

Relationship:

```mermaid
erDiagram
    DATASET_VERSIONS ||--o{ POPULATION_CELLS : contains
    POPULATED_AREAS o|--o{ POPULATION_CELLS : owns
    POPULATED_AREAS ||--o{ TOWNS : contains
    POPULATED_AREAS ||--o{ AREA_VERSIONS : has
    TOWNS o|--o{ UNRESOLVED_TOWNS : resolved_to
    TOWNS ||--o{ TOWN_EXTERNAL_REFS : identifies
    POPULATED_AREAS ||--o{ AREA_METRO_MEMBERSHIPS : overlaps
```

This is a logical model, not final SQL DDL. The schema designer may normalize metadata, cell assignments, snapshots and lineage differently while retaining these relationships and constraints.

### 4.1 Dataset versions and ingestion metadata

Suggested tables: `dataset_versions` and regional fetch/ingestion records.

| Attribute | Meaning |
| --- | --- |
| dataset_version_id | Internal immutable dataset-version identifier |
| provider, product, release, epoch | Product identity, release/version and observation or estimate year |
| source_uri, license, attribution | Source and use requirements |
| crs, grid_origin, resolution, dimensions, nodata | Native grid definition and missing-value semantics |
| units, checksum/ETag (if available) | Validate interpretation and identify source revisions |
| source_released_at | Actual publication time if known; nullable |
| release_checked_at | Actual time we last checked the provider |
| fetched_at, next_check_at | Actual retrieval and separately scheduled next check, on the relevant ingestion/region record |
| processing_run_id, algorithm_version | Reproducibility and validation history |

Data year, release version, release date and fetch date are not interchangeable. A newly downloaded raster may represent an older population epoch.

### 4.2 Population cells — `population_cells`

Persist cells incrementally in the discovery/refresh footprint. Do not materialize every global grid cell by default.

| Attribute | Meaning |
| --- | --- |
| cell_id | Internal cell record ID |
| dataset_version_id | References the native GHS-POP version/epoch |
| grid_row, grid_col | Global indices in the original grid, not indices within the downloaded tile |
| population | Nonnegative estimated residents, retaining fractional precision; null/flag for NoData |
| land_area_m2 | Permanent land area from aligned GHS-LAND; null when unavailable |
| settlement_class | Corresponding GHS-SMOD class; retain the SMOD version separately |
| population_density | Residents per km² of permanent land, where defined; derivable |
| area_id | Nullable FK to the assigned populated area for the compatible snapshot |
| assignment method / version | Direct settlement membership, fallback or validated correction |
| fetch/run reference | The regional acquisition and associated validation metadata |

**Constraints and invariants:**

- Unique (dataset_version_id, grid_row, grid_col). Adjacent tile downloads and repeated discovery must upsert/reuse the same cell record rather than create duplicates.
- Each cell belongs to at most one populated area in a given compatible snapshot. A null area_id is allowed for unassigned cells.
- Two areas cannot claim the same cell, even if discovered concurrently. Area creation, ownership claims and town association must be transactional. A conflict triggers re-evaluation rather than silent reassignment.
- Do not assign a cell merely because it is within a rectangular acquisition window; membership must be determined by the approved algorithm or administrative resolution.
- Preserve positive fractional population and distinguish zero, missing and unknown ownership. Geometric gap cells may represent zero estimated population; their role in the area geometry must be distinguishable from inhabited cells.
- A new POP dataset version creates a new observation for the same grid location; historical observations are not overwritten by a refresh.

**Historical assignment design:** The current area_id FK is the agreed logical relationship. If assignments must be revised within the *same* source version, retain effective-dated assignment history (e.g., `cell_area_assignments(cell_id, geographic_snapshot_id, area_id)` with a uniqueness constraint on cell and snapshot). In either implementation, ensure only one active owner and preserve historical ownership. Do not double-count old and new versions in the same population total. This is a suggested implementation option, not a requirement to keep two redundant authoritative owner fields.

### 4.3 Populated areas — `populated_areas` and optional `area_versions`

Use a stable project-owned area ID, independent of the source dataset, town name or administrative boundaries.

Each validated area version should retain:

- Area ID, geographic snapshot ID, dataset/region version references, creation/update time, validation status and method.
- Area geometry (preferably a native-grid cell mask and optional derived polygon/multipolygon; avoid using a bounding rectangle as settlement geometry).
- Combined estimated population, including the definition of which cells contribute.
- Native grid resolution and original residential distribution through the population-cell relationship.
- Population-weighted latitude/longitude, and optionally the projected weighted centroid and distribution summaries.
- Settlement classes and class-specific population fractions.
- Metropolitan-area associations, overlap population/fraction, source vintage and confidence.
- Derived density and area metrics.
- Matching/algorithm parameters, supporting evidence, uncertainty or completeness flags.
- History/lineage links for growth, split, merge and retirement events.

Keep immutable versions of derived area facts when published, and maintain a reference to the active validated version. A geometry or membership revision does not automatically create a new identity; split/merge ID policy remains to be designed.

#### Density metrics

Store or derive the following under explicit definitions and a versioned calculation method. Do not rank higher or lower density as universally preferable.

| Metric | Definition |
| --- | --- |
| Settlement extent area | Geometric area of all cells in the accepted area definition (including explicitly owned gaps if they form part of that definition) |
| Settlement land area | Sum of available permanent land within the accepted area |
| Inhabited area | Geometric area of cells meeting an explicit inhabited criterion (e.g., positive estimated population); store threshold |
| Inhabited land area | Permanent land area of those same occupied cells |
| Overall land density | Total population divided by settlement land area |
| Inhabited land density | Population of occupied cells divided by occupied permanent land area |
| Population-weighted density | Mean of valid cell land densities weighted by the resident estimate in each cell |
| Distribution summaries | Optional quantiles of population density/elevation/etc., with valid population weight and method |

When the denominator is zero or missing, density is unknown. Record land coverage and do not silently divide a partial population by unrelated land. Preserve the metrics' units (e.g., people/km²) and definitions.

### 4.4 Named communities — `towns`

- Project-owned stable town_id and required area_id referencing an accepted populated area.
- OSM element type and ID (the pair is the external identity), place type, preferred name, alternative names, country and administrative context.
- Validated downtown/center coordinate and source; optional boundary geometry if available.
- Matching method, status, confidence, validation and update metadata.
- External references to GeoNames, Census GEOIDs and future regional identifiers in a normalized cross-reference table.
- Store separate versioned residential center/footprint, method, GHSL epoch, boundary version, confidence and diagnostics, in addition to downtown and source anchor. A town-specific boundary overlay is a read-only view of shared population cells, not a second physical-area ownership assignment.
- Future town-specific amenities/walkability, climate and socioeconomic data belong to separate downstream tables. Reuse results only when the measurement geography and method are identical.

Discover settlement-type OSM elements (cities, towns, villages, hamlets and other genuinely relevant named populated communities). Suburbs, neighborhoods, localities and isolated dwellings require a clear inclusion/deduplication policy; do not treat all OSM place nodes as independent towns. Handle the same named place represented by a node and relation/way as one community where verified. Name alone is not a unique key.

If several towns share an area, retain the combined estimated settlement population and the official administrative population for each town where available. These answer different questions: size of the surrounding populated settlement versus legal/reporting place. Offer the appropriate population basis explicitly in search and display; do not conflate them or invent town-specific population by dividing a shared cluster arbitrarily. Retain Census or national reporting IDs, period, geography, estimate/measurement method, uncertainty (including ACS margins of error when available) and definition. An OSM hamlet without a Census place remains eligible for discovery; do not label a surrounding demographic geography as the hamlet itself.

**Separate population and urban context fields.** Preserve the official administrative count and reference year, GHSL estimated population for the accepted town-specific footprint, physical settlement population and metro/FUA membership (with source, epoch and overlap). These are not interchangeable. Preserve Picker's existing large-metro exclusion; add optional independent filters for physical settlement size, municipal size and proximity/separation from larger settlements. A small municipality embedded in a continuous urban area need not qualify for a user who wants an independent small town. The town's climate location must not change merely because its metro membership or user filter changes.

### 4.5 Administrative work queue — `unresolved_towns`

Do not insert an unvalidated place in the active valid-town table. Keep source candidates and an administrative queue for named places whose association could not be established. A named hamlet need not have Census or Wikidata corroboration to be a valid community; independent habitation evidence is useful but does not establish the exact identity or population. Support distinct statuses for inhabited/validated, habitation unverified, no detected population in the tested epoch/footprint, historically inhabited, and confirmed abandoned. Retain nonresidential and unresolved names for future re-evaluation; do not show confirmed abandoned places as current residential towns. Zero estimated population is not proof of abandonment.

Suggested fields: investigation ID, OSM type/ID, name, country/region, original and candidate coordinates, source metadata, reason code, candidate area IDs and supporting evidence, detected/last-checked timestamps, matching algorithm version, status, admin notes, resolved_at, resolved_town_id.

Statuses: pending, needs review, resolved, dismissed. Retain resolved/dismissed records and rationale to prevent repeatedly investigating the same issue. Re-run pending cases after algorithm improvements before adding manual work.

Reasons include:

- No eligible area or insufficient/NoData evidence.
- Multiple plausible matches or conflicting external identities.
- Uncertain name/center, duplicate OSM representation or a genuine mismatch.
- Partial acquisition footprint / cluster truncated by the read window.
- Overlapping ownership claims, or an existing relationship affected by a split/merge.

An unnamed population concentration is **not** itself an unresolved town. It may remain an unassigned set of cells or a separately identified populated area with no town reference. No downstream town requests until a named community is validated. Distinguish this admin queue from future incomplete-climate-data candidates presented to users.

## 5. Discovery algorithm

```mermaid
flowchart TD
  A[Discover OSM named place] --> B{Known valid town association?}
  B -->|Yes| R[Reuse current accepted area]
  B -->|No| C[Verify name and OSM center; match administrative boundary if available]
  C --> D{Existing validated area match?}
  D -->|Unambiguous| R
  D -->|No| E{Center in recognized SMOD cluster?}
  E -->|Yes| F[Load complete connected cluster]
  E -->|No| G[Trace unassigned residential cells]
  G --> H{One credible adjacent area?}
  H -->|Yes| R
  H -->|None| I[Discover independent POP cluster]
  H -->|Ambiguous| Q[Administrative investigation]
  I -->|Valid and exclusive| J[Create populated area]
  I -->|Uncertain| Q
  F -->|Valid and exclusive| J
  F -->|Uncertain| Q
  J --> K[Assign cells and calculate area data]
  K --> L[Insert or update valid town]
  R --> L
  L --> T[Calculate town residential center and context separately]
  T --> M[Eligible for later downstream processing]
```

### 5.1 Identify the town and reuse existing results

Process OSM discoveries independently of a user search. Use the external object identity plus corroborating information to detect existing towns and potential duplicates. If an existing association remains valid for the active regional snapshot, reuse it. Missing/failed OSM data should not automatically remove a known town. If the center is inconsistent, investigate instead of silently substituting the closest named place.

An existing area containing the verified center can also be reused. This applies to both SMOD-derived and previously accepted fallback areas. If two areas appear to contain the same cell, treat that as an invariant violation.

**Administrative crosswalk (tested in Washington).** Regionally join official place GEOIDs to available boundaries, preserving source names, qualifiers, geometry vintage and the original Census anchor. Compare normalized names with OSM settlement-type candidates and evaluate point-in-polygon membership. A unique name inside the corresponding polygon is strong provisional evidence; multiple representations, same-name places, alternative names and newer markers outside older boundaries require further checks. Prefer an appropriate settlement node to a same-name locality representation where corroborated; preserve alternate external IDs rather than delete them. Do not automatically resolve a name mismatch by choosing the nearest node. Use geographic distance as a diagnostic, not an absolute veto (Roslyn). Maintain official places with no OSM match as candidates; consider OSM area/relations, alternative names, GNIS/other regional sources and administrative references during review. Do not require all named communities to have a Census identity.

### 5.2 Direct containment (primary method for physical settlement context)

1. Transform the verified OSM point to the native SMOD grid.
2. Determine whether its cell belongs to a recognized cluster (class 13 or urban classes 21/22/23/30).
3. Extract the appropriate connected cluster from the original grid, extending the acquisition window when the connected component reaches a boundary. Tile seams must not split a settlement or cause duplicate area IDs.
4. Use aligned higher-resolution GHS-POP cells inside the accepted extent. Respect any previously validated assignment and reconcile conflicts.
5. Create or reuse the area ID, calculate the area facts and associate the town.

No custom gap-bridging is required for accepted SMOD areas. Do not automatically enlarge their boundaries to reproduce administrative populations. If significant external population or a boundary conflict warrants refinement, record it as a distinct, validated extent revision rather than blindly merging it.

### 5.3 Boundary association (town just outside a recognized area)

Duvall demonstrated that a commercial or historic center can fall outside a qualifying settlement grid cell while still being connected to its main residential area.

1. Start at the verified town center in the detailed GHS-POP grid. Resolve a non-populated center only if there is plausible local evidence; do not choose an arbitrary distant seed.
2. Trace contiguous **unassigned** residential cells without gap-bridging in the initial association test. Use a configurable occupancy/density criterion and neighborhood connectivity.
3. Inspect the occupied cells bordering established areas. Record which owners are touched, adjacency counts, distance and other corroborating evidence.
4. If there is a single convincing existing settlement association, associate the town to that area. No new independent populated area is needed. Do not absorb its cells into a separate fallback area.
5. If multiple candidate owners or insufficient/misleading evidence exist, defer to validation/queue; nearest alone is not sufficient. If no credible neighboring settlement exists, attempt independent discovery.

The boundary-association step changes town identity linkage, not automatically the accepted area's extent. Preserve evidence of unassigned fringe cells for later extent evaluation. This avoids accidental reassignment, double-counting and inappropriate merging.

### 5.4 Independent settlement discovery (fallback)

Use only when the town has no accepted existing settlement match. Skagway and Haines are the primary prototype examples.

- Use the detailed native 100m GHS-POP grid. Build an occupancy mask using configurable estimated population or density thresholds.
- Mask out all recognized SMOD territories and previously claimed cells before discovery. Also apply a suitable NoData/water/terrain policy; the initial experiment used classes 11 and 12 as eligible cells, not a fine-resolution land barrier.
- Find the connected component associated with the verified OSM center. Permit controlled gaps for nonresidential spaces such as streets, schools, sloughs, parks or open land. Do not bridge across unrelated settlements or through protected cells; apply the mask after every expansion step.
- Sum the population of all selected cells, not just the threshold-passing core, if those cells are part of the accepted membership. Record which cells are occupied versus gap/footprint cells.
- Avoid runaway connected growth: detect long narrow links, sparse connecting development, conflicting OSM centers, excessive parameter sensitivity, and component contact with the window edge. Extend the acquisition footprint if necessary to complete a plausible component; never silently publish a clipped area.
- If the result is sufficiently reliable and mutually exclusive, create the area and link the town. If multiple town names belong to the same resulting physical settlement, link each town to that area rather than duplicate it. Otherwise queue for investigation.

Prototype thresholds were 0.25, 0.5, 1 and 2 estimated residents per 100m cell, tested with zero, one and two iterations of eight-neighbor dilation. Dilation counts are experiment parameters, not measured walking distances or final universal thresholds. One iteration expands the mask by one grid cell on both sides of a gap; actual bridge length depends on geometry/connectivity. Repeated dilation can absorb long chains of sparse development, so validate gap policy on diverse geographies.

### 5.5 Finalize area and town

- Validate completeness, cell ownership uniqueness, native CRS and source versions.
- Calculate total population, area/density, population-weighted center and other derived statistics. Compute the centroid with cell-center coordinates in a suitable spatial representation and weights equal to estimated residents; transform the result for display. Retain the cells, not only the centroid.
- Intersect the population distribution with available GHS-FUA extents. Retain overlap fractions by metro identity and vintage, not just a yes/no flag. Future metro population thresholds are user choices.
- Persist the area/cells and town association transactionally. Only expose a validated town/area to downstream work. Store the method and diagnostics.

### 5.6 Town-specific residential center and independent urban context (decision 2026-12-29)

For climate and elevation, choose a representative inhabited location for the named town; for Phase 2 walkability, retain its verified downtown location and residential distribution separately.

1. When a compatible administrative/reporting boundary is available and represents the intended town, calculate a population-weighted center of GHS-POP cells in that boundary. Use native equal-area coordinates and transform the weighted mean to WGS84. The tested initial implementation selects cells by center inclusion, not fractional area allocation.
2. Check coverage, nonnegative weights, multiple disconnected concentrations and whether the weighted center lies inside the boundary and in a plausible residential vicinity. A weighted center may lie outside a concave/multipart boundary or in an uninhabited gap; flag it and consider a nearest occupied representative cell or separately validated main-settlement footprint rather than blindly sampling it. For large heterogeneous municipalities such as Valdez, retain both municipal and main-settlement views and select the intended scope explicitly; do not merge distant populations merely because the municipality contains them.
3. Without an appropriate boundary, use the accepted settlement cluster or a validated fragmented/combined settlement association (Truckee). For insufficient evidence, permit a verified OSM center as a reduced-confidence location, then a documented official anchor only as a lower-confidence last resort. An unresolved identity is still not eligible for automatic town-specific publication.
4. Retain every scope and method in provenance. Keep the larger continuous physical settlement's population and metro/FUA membership independent of the town center. Share native population cells and physical-area membership; polygon overlays do not claim a second physical owner. Climate sampling can use the town center for the initial design, with population-weighted multi-cell sampling as a future validation option.

Do not let the population of the Seattle urban area determine Woodinville's climate coordinate, or its municipal population alone determine whether it satisfies a small-town preference. These are separate metrics.

## 6. Incremental ingestion, refresh and concurrency

### Acquisition strategy

- Discover by region or spatial work unit rather than ingesting all global rasters at startup.
- Retrieve relevant windows/tiles of cloud-optimized rasters and expand as necessary to capture complete components. Cache reusable source tiles/versions where practical; materialize cells and metadata as processed.
- Deduplicate source downloads, cells, existing areas and OSM identity. Keep a regional coverage/ingestion record, including NoData or zero-population coverage as needed, so missing rows do not imply empty land.
- Use stable global grid indices across tiles. Keep all contextual cells needed for matching, even if they remain unassigned. Store only validated accepted area memberships.
- Evaluate storage/partitioning/index strategies empirically. PostgreSQL/PostGIS is a proposed implementation option, not a fixed requirement; bulk raster processing can occur outside the DB while cell ownership and published facts reside in the DB.

### Refresh schedule

Record actual `fetched_at` separately from `next_check_at`; stagger initial check dates by region and advance scheduling from the actual successful fetch/check as appropriate. Detect new release versions where provider metadata permits; do not re-fetch an unchanged source indefinitely merely because a time interval elapsed. If release availability is unclear, keep the uncertainty explicit.

Refresh neighboring cells as a coherent **regional unit**, not cell-by-cell across unrelated dataset epochs. Process a regional snapshot with sufficient surrounding context and compare boundary connectivity against adjacent work units. Old and new regional snapshots may coexist while rollout proceeds, but published calculations must not sum or join incompatible populations or allow conflicting owners across a refresh seam.

Proposed workflow:

1. Check availability of a new dataset version (independently for each provider).
2. Acquire a complete candidate regional snapshot plus relevant neighboring context; retain versions of POP, SMOD, LAND, FUA and OSM used.
3. Re-run matching, connectivity, population and density calculations.
4. Compare with previous accepted area and town relationships. Identify changes in extent, potential merges/splits and ownership conflicts.
5. Validate and atomically publish a coherent active snapshot. A failed/unfinished refresh leaves the previous validated geography available.
6. Retain previous validated geographic facts and meaningful membership/identity history under the selective retention policy below; replace current-only feature snapshots after successful publication. Update future check scheduling. Requeue ambiguous identities for review while preserving previous accepted results as appropriate, clearly marked stale where needed.

A region boundary is a processing convenience, not a settlement boundary. A cross-region settlement must be reconciled before publish; use joint refresh or a consistent snapshot reference. Do not allow older and newer cell observations of the same physical location to become simultaneous owners in one active view. Concurrency-safe transactions and explicit idempotent run states are essential. Exact lock scope, region partition, lineage policy and historical retention costs remain implementation work.

### Regional OSM ingestion and shared local queries (decision 2026-12-29)

Prefer a regional bulk snapshot over thousands of town-by-town Overpass calls. [Geofabrik](https://download.geofabrik.de/) distributes OSM PBF extracts by country and subregion; [Pyosmium](https://docs.osmcode.org/pyosmium/latest/) can stream selected nodes, ways and relations. Washington regional acquisition and extraction completed successfully in the December 29 experiments (see section 7.6). The 367,849,799-byte PBF yielded 3,251 named place nodes in 170.5 seconds and 47,665 selected amenity feature records in 173.9 seconds in separate passes. Roslyn and Leavenworth reproduced the known OSM nodes. These are counts of tagged elements, not deduplicated establishments or exhaustive populated places. The current place extractor is node-only; handle mapped areas/relations in future, reconcile seams and deduplicate by verified identity rather than name alone. Use the scripts and cached output listed in Appendix A. A combined regional pass is an implementation optimization, not yet measured.

The regional worker should extract the smallest useful set of features with native IDs, geometry, selected tags, source version and coverage. Shared geographic layers serve independent downstream workers through local spatial queries (PostGIS is the proposed storage/query engine). Include amenity/shop points and relevant geometry, parks, trails, sidewalks, pedestrian/road connectivity and transport features only to the extent required by a defined metric. For routing, retain referenced node coordinates and way connectivity, access restrictions and necessary relation information; do not assume a points-only extract supports walking-network analysis. Validate extract-based walkability against Picker's existing Overpass results before replacing the latter. OSM feature existence is not proof of current service, opening hours or accessibility; absence may indicate mapping incompleteness.

For later accessibility calculations, carry forward Picker's specialized US sources (CMS for healthcare facilities, NCES/IPEDS for higher education, IMLS for public libraries); reconcile with OSM rather than double-counting. Particularly for rural healthcare, verify operating status and service type (e.g., hospital, emergency department, rural emergency hospital, urgent care, clinic), prioritize refresh for critical services and distinguish confirmed absence from missing information. Preserve practical/lifestyle amenity categories as configurable defaults rather than fixed scoring rules: a bank or library may be essential to one user and optional to another. Separate source ingestion, objective accessibility calculation (mode and travel time/distance) and user-defined preference scoring. These are Phase 2 design notes; geometry resolution, deduplication, routing and accessibility validation are not demonstrated by the bulk extraction test.

Collect official Census place IDs, boundaries, administrative counts and useful demographic inputs (e.g., age distribution, income, housing, education) during the corresponding regional acquisition, where data exist. Retain actual reporting period, geography and margin of error where published. Do not infer a Census population for an unincorporated community by assigning an unrelated administrative total. Geographic resolution, demographic derivation, climate, and walkability remain separate consumers of shared source data.

For the initial implementation, favor full periodic **regional** refreshes if feasible; defer incremental OSM replication diffs until the cost/benefit is measured. Overpass remains useful for targeted diagnostics, exceptional gaps and confirmation. The worker lifecycle:

1. Check upstream source version/checksum and region coverage. Skip unchanged input when extraction/matching versions also match.
2. Download one region at a time (or limited concurrent regions within a disk budget) into a temporary file. Use completion/integrity checks, then atomically rename. Never parse a partial file as a complete region.
3. Extract selected feature types and shared source records; stage a replacement regional inventory, with acquisition timestamp, source release and extractor version. Include a sufficient boundary buffer/context for crossing roads and settlements. Deduplicate objects across overlapping source extracts.
4. Validate the complete candidate: parse success, required fields, coordinates, expected coverage, count changes and known regression places. Check that disappearing features are credible and not artifacts of a failed or partial download or filter change.
5. Atomically publish approved data; preserve the previous validated live inventory on failures. Reconcile adjacent region seams before publication. Mark only affected downstream metrics stale where feasible, with dependency references and retryable job records. Do not make a valid old value look current when refresh failed.
6. Delete temporary raw PBF and unneeded intermediate files only after publication and verification, unless pinned as a regression fixture or needed for a pending retry. Do not commit raw archives or credentials to Git. Peak storage should depend on the regional processing budget rather than the entire world.

The raw global OSM database is not a desired permanent dependency. Keep the specific features needed to answer supported questions, with versioned extraction rules so future metrics can request richer data on a subsequent regional refresh. Review OSM ODbL attribution and redistribution obligations before publishing the database or derived products. [Overture Maps](https://docs.overturemaps.org/) GeoParquet divisions/transportation/POIs is a future alternative to evaluate, not a selected source.

### Selective retention and provenance (decision 2026-12-29)

**Provenance does not imply retaining every historical copy of every feature.** Define retention per data type, separate from refresh cadence. Preserve geographic history and time-series facts useful for comparison; maintain only the latest validated snapshot for frequently changing features primarily used to describe current conditions. Persist shared compact release/run records (section 4.1), referenced by retained features/results rather than repeating metadata per object. Separate release date, data epoch, availability check, acquisition time and processing version. A historical release reference establishes lineage, not a guarantee that deleted source bytes can be reproduced later.

| Data type | Retention policy | Rationale |
| --- | --- | --- |
| Project-owned town/area IDs, external ID associations, splits/merges | Durable identity and meaningful effective-dated history | Stable references, continuity and reconciliation |
| OSM center, population-weighted center, elevation and geographic association | Version on material change, with source/method/validity interval | Explain historical geographic decisions and downstream changes |
| Administrative boundaries and accepted settlement membership | Version meaningful changes; reuse unchanged geometry and cell references | Preserve comparable geographies and membership without repeated copies |
| GHSL cell estimates and population facts | Append meaningful epochs/revisions within the required discovery footprint; deduplicate identical observations | Population trends and reconstructable accepted geography |
| Census counts and demographic facts | Append by reporting period and geography; distinguish revised estimates | Historical trends and comparability |
| Climate observations, aggregates and normals | Keep periods and meaningful revisions required for comparisons/trends; domain-specific retention | Climate history matters, but raw redundant caches do not |
| Grocery stores, restaurants, libraries and other amenities | Replace with latest validated regional snapshot | Historical shop presence is not an initial Probe requirement |
| Road/pedestrian/transport network | Replace with latest validated regional snapshot | Current connectivity matters |
| Walkability and amenity-access metrics | Replace current result after successful recalculation; retain compact provenance | No historical walkability requirement at launch |
| Raw PBF, downloaded archives, redundant intermediates | Temporary or bounded cache; retain only required fixtures or non-recoverable evidence | Limit disk and database growth |
| Dataset releases, processing runs, validation/failure status | Compact historical log; retention of verbose logs separately bounded | Source lineage, debugging and audit |

Use three explicit update behaviors: **replace current**, **version on change**, and **append by reporting period**. A newly checked or downloaded dataset does not by itself create a new coordinate record. A change of source, algorithm, geometry, membership or quality can matter even if displayed coordinates round to the same value. Store identity and effective intervals without copying unchanged values or geometries; reference shared immutable versions as appropriate. Preserve previous accepted geographic snapshots needed for comparisons and regression tests. Broader storage/compaction thresholds, retention lengths for operational logs and exact deletion/recovery procedures remain implementation decisions.

For current-only data, publish complete scoped snapshots atomically or use equivalent validated version-pointer transactions. A genuinely deleted grocery store should disappear from the current view after successful validation; a temporary service or parser failure must not remove it. Preserve a prior snapshot only as long as necessary for safe publication/recovery, not an indefinitely growing historical POI table. Existing results referencing a prior release must either be refreshed or marked stale; historical geographic facts remain queryable after a current-feature refresh. This is a logical policy, not final database DDL.

## 7. Experimental evidence (2026-12-20 to 2026-12-29)

These are exploratory calculations from downloaded 2020 GHS-POP/GHS-SMOD R2023A data, not official municipal population statistics, and not a statistically representative validation sample. Native-grid runs supersede the earlier WGS84 classification where they differ. Some preliminary Washington test coordinates were from the existing PP cache; Duvall, Skagway, Haines, Valdez, Sitka, Clinton, Columbia Beach, Coupeville, Langley and Roslyn were independently checked against OSM place nodes during the investigation. No production code or DB was changed.

### 7.1 Initial containment and metro tests

The original WGS84 raster experiment directly matched 8 of 11 OSM/cache centers. Native-resolution Valdez subsequently passed direct containment, illustrating why original grids matter. Skagway and Duvall remained genuine exceptions; Haines was added as another rural-cluster exception.

- Clinton and Columbia Beach were in the same reconstructed rural cluster; Langley and Coupeville belonged to different clusters. A crude GHS-POP gap experiment had over-merged southern Whidbey Island, supporting use of established clusters first.
- A separate GHS-FUA experiment (2015 modeled Seattle metro, 2020 population, 2024 Census polygons used only for that validation) placed Woodinville, Duvall, North Bend, Clinton and Langley nearly entirely or entirely inside Seattle's modeled functional area. Coupeville, Port Townsend, Roslyn and Leavenworth had no overlap with that Seattle FUA. This demonstrates distinction between physical settlement and metro relationships, not a present-day determination or a proof that unlisted areas are independent.

### 7.2 Skagway and Haines

| Town | OSM center (lat, lon) | Native 1km SMOD class | Qualifying cluster population | Surrounding 7×7-cell population |
| --- | --- | ---: | ---: | ---: |
| Skagway | 59.4553914, -135.3153336 | 12 | 301 | 935 |
| Haines | 59.2358333, -135.4450000 | 12 | 442 | 1,581 |

The qualifying clusters fall short of the 500-resident SMOD threshold. Skagway's central cell had about 301 residents and land-adjusted density 307/km². Haines had two qualifying contiguous cells (about 388 and 54 residents, approximately 677 and 350 people/km² after adjusting for land). Both are real communities even though SMOD omits their rural cluster designation.

Native 100m fallback run, occupancy threshold 0.5 estimated residents/cell:

| Town | Strict connectivity | One dilation | Two dilations |
| --- | ---: | ---: | ---: |
| Skagway | 625 | 673 | 979 |
| Haines | 826 | 1,701 | 1,715 |

The two-dilation Skagway component had an approximate population-weighted center of 59.46129, -135.31072; Haines 59.23216, -135.44696. The experiment did not use Census borders or a target town population. Nearby water, sloughs and nonresidential land can create valid gaps. Both windows lacked reserved recognized clusters, so the protection rule was tested separately at Duvall.

### 7.3 Duvall — boundary association and safety guard

Verified OSM node (47.7423219, -121.9856782) matches the existing cached coordinate. The town center was class 12, about 37m from a reconstructed class 21/23 boundary **in projected grid distance**. The candidate cluster contains 7 native 1km cells and ~7,464 people. Its populated fragment touches that one cluster (12 adjacent occupied reserved cells in the 0.5-resident threshold experiment); the next nearby rural and broader urban clusters were much farther away.

Strict contiguous diagnostic component at threshold 0.5: 7,937 residents, of whom 7,441 (93.75%) were in the recognized Duvall cluster. This represented 99.7% of that cluster's population. Varying threshold 0.25–2 gave 93.56–94.58% of the seed component inside it. The diagnostic traversal across reserved cells was read-only; it was not an ownership assignment.

| Gap settings | Unrestricted diagnostic | With existing clusters protected |
| --- | ---: | ---: |
| Zero | 7,937 | 217 |
| One | 21,391 | 218 |
| Two | 180,879 | 218 |

The unrestricted two-dilation result reached the acquisition boundary and incorrectly joined distant development; it is not a valid population figure. Masking protected cells yielded no reserved-cell overlap. The 218-resident fragment is not a convincing standalone Duvall area. Link the town to its existing recognized area; retain unassigned fringe evidence rather than automatically adjusting the accepted area.

### 7.4 Valdez — municipal extent is not settlement extent

Correct OSM node: 61.1299396, -146.3493630. The original 1km SMOD grid classifies it as 13 (three connected cells, ~2,090 residents), while the preliminary WGS84 grid classified the point as 12. The Census coordinate (61.083621, -146.317179) was class 11 with zero estimated residents in its 100m cell, near the oil terminal. The main town is a direct native-grid match.

Unrestricted *diagnostic*, not a proposed area override: the main connected group contained 2,228 residents with strict connectivity, 2,316 with one dilation and 2,373 with two or three dilations. Separate concentrations remained.

| Diagnostic component | 2020 modeled residents | Approximate weighted center (lat, lon) |
| --- | ---: | --- |
| Main Valdez (two-dilation diagnostic) | 2,373 | 61.13391, -146.36320 |
| Airport vicinity | 717 | 61.12644, -146.25535 |
| Robe Lake vicinity | 530 | 61.09873, -146.19922 |
| Farther inland | 155 | 61.06171, -146.00912 |

Combined, the four contain 3,775 people, close to but not a reconciliation of the cached Census municipal figure 3,847. The resident estimates, geographic definitions and years differ. Official Valdez planning information confirms a large municipality with outlying residential neighborhoods. The project owner's firsthand knowledge indicated those developments did not feel part of the main town.

**Decision:** Keep the existing recognized settlement as Valdez's initial accepted area; do not automatically merge outlying concentrations or enlarge it to match a Census figure. Keep the 2,373 result as diagnostic evidence of nearby fringe, not as a production area assignment. Other clusters need a validated named community before becoming towns. Unnamed concentrations need not enter the admin town queue.

Other earlier comparisons using rectangular windows produced GHS-POP estimates of 990 (Skagway) and 3,119 (Valdez) versus WorldPop estimates of 1,203 and 4,320. They demonstrate model/extent differences, not ground truth. Population-weighted climate comparisons in those rectangles were much more consistent than the Census-point values for mountainous Skagway; later phases should revisit this using accepted cell ownership.

### 7.5 Sitka — residential distribution and direct matching

OSM town node 57.0524973, -135.3376120 is class 22 in the native SMOD raster. Eight-neighbor urban component: 18 cells, ~7,977 estimated residents; four-neighbor component: 16 cells, ~7,947. The eight-neighbor population-weighted center is 57.06064, -135.33955. Approximately 4,001 residents lived within a geodesic mile of the OSM downtown point in the modeled 2020 cluster, leaving about half outside that radius. No fallback required.

This validates retaining residential geography even when a town-center point matches. Future walkability can distinguish downtown access from resident-weighted access to amenities; Phase 0 does not calculate either.

### 7.6 Washington regional OSM ingestion and habitation screening (2026-12-29)

| Output | Records | Bytes | Extraction time |
| --- | ---: | ---: | ---: |
| Geofabrik Washington PBF | — | 367,849,799 | Download time not measured |
| Named place nodes | 3,251 | 191,432 | 170.5 s |
| Selected amenity elements | 47,665 | 2,550,146 | 173.9 s |

Combined CSV outputs total 2,741,578 bytes (~2.61 MiB, 0.75% of the PBF size). This is a reduction for selected attributes only, not the size of a complete routing or geometry database. The two passes were separate, not a benchmark of a combined extractor. Node inventory includes 19 cities, 138 towns, 282 villages, 1,508 hamlets, 222 suburbs, 432 neighbourhoods, 80 quarters, 394 localities, 58 isolated dwellings and other place types. Of the 1,947 city/town/village/hamlet nodes, 383 have an OSM population tag and 681 a Wikidata identifier. For hamlets alone those counts are 32 and 276 of 1,508; tag presence alone is not verification. Verify region membership; PBF extracts can cover border context. Do not assume every record is in Washington.

Amenity representation examples (node / way / relation): banks 755 / 1,141 / 5; libraries 132 / 310 / 1; hospitals 6 / 111 / 3; supermarkets 403 / 666 / 2; parks 111 / 7,063 / 612. The initial extractor gives coordinates only for nodes. Ways and relations therefore matter, but some objects may represent the same facility. Resolving geometry, service status, deduplication and walking accessibility are deferred to Phase 2.

**Habitation screening:** remote native 100m GHS-POP 2020 reads were ordered by 512×512 raster block, cached by OSM ID, and checked in approximate 500 m / 1 km native projected neighborhoods. The first 10 completed in 2.5 s and the remaining 1,498 in 18.1 s (20.6 s total across two runs). All 1,508 had complete 1 km raster coverage in this experiment.

| Modeled population within approximate 1 km | Hamlets |
| --- | ---: |
| Zero | 73 |
| Positive, under 10 | 208 |
| 10–49 | 258 |
| 50–99 | 180 |
| 100–499 | 489 |
| 500+ | 300 |
| Incomplete coverage | 0 |

1,435/1,508 (95.2%) had positive nearby estimates. The categories are diagnostic, not acceptance thresholds; distances in Mollweide are approximate, and overlapping neighborhoods measure local population, not exclusive hamlet populations. Goshen had ~455 nearby modeled residents; Kingsgate ~9,119, demonstrating that OSM place classes do not by themselves determine settlement size. The 73 zeros (including a marker named Nesika (submerged)) remain unverified candidates, not 73 confirmed ghost towns. Some may be historical, seasonal, misplaced or have changed since 2020. Preserve named candidates and investigate rather than require another named source or reject all small communities.

### 7.7 Washington Census identity crosswalk (2026-12-29)

Picker exported 639 Washington place records. The 2020 TIGER/Line Washington place archive (2,826,224 bytes, EPSG:4269) contains exactly the same 639 GEOIDs, no missing IDs on either side and no invalid geometries in the test. This confirms inventory membership for the tested place geography, not the vintage or accuracy of every population estimate.

| Name-based result | Initial | With county qualifier normalization |
| --- | ---: | ---: |
| Provisional (unique primary type within 10 km) | 510 | 510 |
| Ambiguous | 51 | 55 |
| No name match | 45 | 41 |
| Secondary type | 32 | 32 |
| Unique distant match | 1 | 1 |
| Total | 639 | 639 |

3,133 OSM candidates after residential/secondary type selection. Initial name evidence existed for 594 of 639; normalization of terminal “CDP (County)” qualifiers recovered four additional names. No selected same-name node was claimed by multiple Census places in these runs. The unique distant match was Roslyn (12.32 km from Picker anchor). Of 55 ambiguous matches, 43 had a nearest candidate within 5 km and next candidate at least 20 km away; these thresholds are exploratory diagnostics, not acceptance policy.

| Name + 2020 polygon result | Places |
| --- | ---: |
| Unique name inside | 586 (91.7%) |
| Multiple same-name nodes inside | 9 |
| Different name(s) inside | 22 |
| No selected OSM node inside | 19 |
| Name match outside | 3 |
| Total | 639 |

Roslyn, Camas, Vancouver and Leavenworth had a unique corresponding node within the polygon. Lacey, Woodinville, Snohomish, Kenmore, Algona and Oso had a settlement-type representation plus a same-name locality in the boundary; prefer the verified settlement node provisionally, retain alternate IDs. Cottage Lake, Grapeview and Wilderness Rim require additional adjudication. The three name matches outside their polygons were Boulevard Park, Eschbach and Greenwater. Review alternative names, official polygon changes, OSM area-only mapping and absent/misplaced nodes; do not auto-match nearest or reject all outside candidates. A 2020 polygon/current OSM conflict is not proof of error.

### 7.8 Boundary-constrained residential centers and US geography regression (2026-12-29)

The seven-place prototype used native 100m GHSL estimated residents in cells with centers inside the 2020 Census polygon, weighted in Mollweide then transformed to WGS84. Total time 7.1 s, no missing cells, all seven weighted centers inside their corresponding polygon. Population estimates are not official counts. Picker population reference year has not been verified.

| Place | Picker population | GHSL modeled population | Populated cells | Residential center (lat, lon) | Geodesic displacement from Picker anchor |
| --- | ---: | ---: | ---: | --- | ---: |
| Vancouver | 195,300 | 201,322.5 | 9,713 | 45.633668, -122.574694 | 1.749 km |
| Leavenworth | 2,569 | 2,335.9 | 265 | 47.596042, -120.666029 | 0.218 km |
| Lacey | 57,737 | 51,257.3 | 3,256 | 47.026234, -122.804802 | 1.939 km |
| Woodinville | 13,438 | 12,476.5 | 1,014 | 47.756389, -122.153190 | 0.501 km |
| Snohomish | 10,239 | 10,771.6 | 808 | 47.923608, -122.092038 | 0.587 km |
| Camas | 27,007 | 23,855.6 | 2,132 | 45.596144, -122.425166 | 0.750 km |
| Roslyn | 1,076 | 1,074.2 | 337 | 47.222760, -120.995158 | 12.242 km |

Roslyn's independent SMOD-cluster-weighted center (47.222748, -120.995351; 857.5 modeled residents) is only ~15 m from its boundary-weighted center even though the footprints differ. The OSM node (47.2230352, -120.993359) lies inside the boundary. The earlier USGS test showed a change from 4,472.9 ft at Picker's anchor (47.27003, -121.141205) to 2,251.6 ft at the cluster-weighted center. Keeping PRISM 1991–2020 dataset constant, annual precipitation changed 68.01 → 36.86 in, annual mean temperature 41.14 → 45.23 °F. These geography effects reinforce Phase 0 as a prerequisite for Phase 1; the new polygon-weighted location itself has not been resampled for climate/elevation.

Earlier nine-town US prototype: native SMOD direct discovery succeeded for eight (Flagstaff, Telluride, Marquette, Duluth, Fargo, Bend, Leavenworth, Roslyn), with 100m population weighting; Truckee was class 12 at the OSM seed and needed a combined fallback. The 17×17-cell SMOD window associated nine SMOD cells with the population seed and reported 107 additional populated 100m cells; combined candidate 5,814.0 modeled residents, center 39.321946, -120.178724, compared with seed-only 5,050.9 at 39.320580, -120.176067 and urban-cluster-only 5,130.3 at 39.321678, -120.178270. These are reasonable center estimates despite incomplete municipal population capture; the associated footprint is preliminary, not a production membership rule. Truckee's elevation shift at the selected combined center was 6,654.8 → 5,984.3 ft. Fargo's 149 km² continuous cluster had 201,591.1 modeled residents; keep this aggregate as urban context, not a municipal count.

**Duluth follow-up regression:** direct class-23 SMOD seed, 56 km² cluster, 57,459.0 modeled residents and cluster-weighted center 46.813848, -92.083121. Census anchor 46.781594, -92.158367; OSM center 46.783829, -92.105268. USGS elevation was 972.8 ft at the Census anchor, 689.6 ft at the OSM center and 1,055.4 ft at the cluster-weighted center. The NOAA station comparison included substantial elevation differences for harbor versus airport stations. Retain cluster membership and population distribution, but test Minnesota boundary-constrained weighting and compare climate locations before selecting the production center. No such boundary-constrained Duluth calculation has been made yet; do not assume it resolves the earlier geography issues.

**Phase 0 presentation status:** regional discovery and extraction, native-raster habitation screening, administrative crosswalk, and town-specific center calculation are demonstrated experimentally. The existing cluster fallback work (including Valdez, Duvall and Truckee) remains necessary. Production spatial schema, generalized multi-settlement disambiguation, country coverage, refresh/concurrency correctness, and Phase 2 amenity geometry/routing are not yet implemented or validated.

## 8. Regression tests and acceptance criteria

Maintain real-world fixtures (dataset versions, native windows/checksums, seed coordinates, expected association behavior, diagnostic totals with tolerances). Exact cluster IDs and estimates can legitimately change across dataset releases.

| Test case | Expected behavior |
| --- | --- |
| Skagway, AK | Valid OSM center versus incorrect Census point; no native SMOD rural cluster; successful candidate fallback with gaps |
| Haines, AK | Correct center; qualifying density but insufficient cluster population; fallback identifies dispersed residential areas |
| Valdez, AK | Native direct match; avoid airport, oil terminal and outlying separate developments as main town; distinguish native/warped grids |
| Sitka, AK | Direct SMOD association despite substantial population away from downtown; retain residential distribution |
| Duvall, WA | Verified center just outside urban cluster; boundary association; protected cell mask prevents duplicate assignment/runaway merging |
| Clinton / Columbia Beach, WA | Named communities can share a rural settlement |
| Langley vs. Clinton, WA | Do not join separate SMOD areas via sparse occupation or over-large gap allowances |
| Coupeville, Leavenworth, Port Townsend, North Bend, WA | Distinct clusters; classification need not imply metro membership |
| Roslyn, WA | Correct OSM center differs dramatically from cached Census anchor |
| Woodinville, WA | Large connected urban geography and modeled Seattle metro membership; component must not truncate at acquisition seam; retain separate polygon-weighted residential center |
| Washington regional OSM | Reproduce place/feature counts for frozen inputs, known IDs, 1,508 habitation-screen outcomes and 639 GEOID crosswalk; verify region overlap, age and node/area coverage |
| Washington boundaries | Unique vs ambiguous/outside matching; preserve name/class alternatives and unresolved candidates; seven residential-center fixtures with missing/inside checks |
| Truckee, CA | Class-12 seed; combined association; compare center stability without requiring municipal population equality |
| Duluth, MN | Direct cluster, coastal/hillside locations and station elevation differences; compare administrative and settlement centers (pending) |
| Fargo, ND | Preserve larger continuous settlement context separately from administrative population and town-specific sampling center |

Synthetic tests: zero population vs NoData; single-cell/empty cluster; exact grid boundaries; diagonal adjacency; touching distinct area owners; ambiguous OSM/GeoNames identity; duplicate node/relation; overlapping tile ingest; split across region boundary; stale/failed provider; repeat discovery; concurrent claim; dataset revision and mixed-epoch guard; atomic publish failure; merge/split lineage; land-denominator edge cases; correct weighted centroid and units.

Initial acceptance goals:

- Stable repeat discovery and idempotent ingest.
- Identical regional reprocessing must not create duplicate coordinate history or current POIs; a verified coordinate change creates a historical version; a confirmed amenity removal changes only the current inventory. Simulate partial download, parse failure and interrupted publication and confirm the previous region remains available. Validate known OSM nodes and compare locally extracted amenities against targeted Overpass results.
- Exactly one owner per assigned cell in an active compatible snapshot; no orphaned valid town or silent overlap.
- Reproducible totals and recorded provenance for every accepted area.
- Confirmed known cases above without Census center dependency and without false cluster merges.
- Do not publish incomplete, truncated or ambiguous clusters as validated.
- Unresolved places require no town-specific downstream fetches; bulk regional sources may already be available. Previous valid data remains available on failed refresh.
- Track discovery counts: new/known towns, automatic matches by method, created/reused areas, counts and rate unresolved by country/region/reason, failures, and algorithm version. A high investigation rate is a systemic quality signal, not an instruction to manually fix every town.
- Validate on additional geographies before claiming global readiness. The initial tests are small and concentrated in AK/WA.

## 9. Implementation sequence

1. Design the new DB and choose spatial storage/partitioning approach; implement version and identity constraints.
2. Create native-grid regional acquisition/cache layer with reusable provider metadata; verify projection, global indices, alignment and missing values.
3. Implement regional PBF ingestion using the measured extraction prototype; add country/region context, named-place deduplication and Census boundary crosswalk with explicit candidate/review states. Preserve amenity extraction as shared acquisition; defer complete geometry/routing validation to Phase 2.
4. Implement existing area reuse and native SMOD direct containment with cross-window completeness and transactional cell assignment.
5. Implement boundary association and record its evidence.
6. Implement protected GHS-POP fallback and tune its gap/density criteria; retain candidate diagnostics.
7. Calculate population, density, centroid, metro overlap and versioned area facts; independently calculate boundary-constrained residential centers with completeness/geometry checks and documented fallback hierarchy.
8. Implement the unresolved queue and admin review states; add reprocessing, statistics and regression tests.
9. Implement staged regional refresh, coherent publication, cross-region conflict resolution and historical retention.
10. Validate against larger US samples plus representative Canada/Europe settlements (including rural, coastal, island, mountain and dense multi-town clusters) before expansion.

## 10. Open design decisions

- Final physical schema, API contracts and implementation choices for Place Probe.
- Physical DB schema, spatial extensions, index/partition design, materialization granularity, bounded cache budgets, selective retention durations and safe deletion/recovery mechanics.
- Final OSM place types and treatment of neighborhoods/suburbs, duplicate objects, places with no mapped center, and fallback/GeoNames authority.
- Confidence and gap/density thresholds, fine-scale water/terrain handling, neighborhood connectivity, and detection of thin bridges or unsafe cluster growth.
- Extent refinement of SMOD boundaries independent of identity matching, including how to treat nearby unassigned fringe and gap cells.
- Matching/refresh policy where towns lie in multiple disjoint areas, clusters straddle borders, or updates change the area relationship.
- Stable area and town identity across changes; versioned membership and split/merge lineage.
- Current global FUA product alternatives/coverage; behavior when metro data are stale or absent.
- Regional socioeconomic matching, reporting-geography compatibility, population growth trends and additional metrics.
- Extend demonstrated bulk OSM extraction to area-only places, complete geometry and regional seams; validate Phase 2 walkability parity, specialized facility integrations, refresh intervals and disk budget.
- Adjudicate nine multiple in-boundary matches and 44 unmatched/different/outside cases; test aliases and official boundary revisions; validate town-specific center methodology for fragmented/multipart places such as Valdez and Duluth, fractional edge-cell policy, and representative occupied-cell fallback.
- Administrative review UI, monitoring thresholds and larger global validation. Scotland field testing remains optional!

These decisions are not blockers to starting the geographic database and core workflow, but experimental thresholds should not be promoted to universal production rules without validation.

## Appendix A — Source and reproduction notes

- [GHSL Data Package 2023](https://human-settlement.emergency.copernicus.eu/documents/GHSL_Data_Package_2023.pdf) — product metadata and settlement classification methodology, particularly section 2.6.
- [GHSL settlement model](https://human-settlement.emergency.copernicus.eu/ghs_smod2023.php) — native Mollweide 1km version.
- [GHS-SMOD AWS registry](https://registry.opendata.aws/ghs-smod/) — classifications and cloud data access.
- [Native 2020 GHS-SMOD raster (COG)](https://jrc-ghsl.s3.eu-central-1.amazonaws.com/ghs-smod/r2023a/54009/1000m/2020/GHS_SMOD_E2020_GLOBE_R2023A_54009_1000_V2_0.tif)
- [Native 2020 GHS-POP 100m raster (COG)](https://jrc-ghsl.s3.eu-central-1.amazonaws.com/ghs-pop/r2023a/54009/100m/2020/GHS_POP_E2020_GLOBE_R2023A_54009_100_V1_0.tif)
- [Native 2020 GHS-POP 1km raster (COG)](https://jrc-ghsl.s3.eu-central-1.amazonaws.com/ghs-pop/r2023a/54009/1000m/2020/GHS_POP_E2020_GLOBE_R2023A_54009_1000_V1_0.tif)
- [Native GHS-LAND 2018 1km raster used for density diagnosis](https://jrc-ghsl.s3.eu-central-1.amazonaws.com/ghs-land/r2022a/54009/1000m/2018/GHS_LAND_E2018_GLOBE_R2022A_54009_1000_V1_0.tif)
- [GHS-FUA product](https://human-settlement.emergency.copernicus.eu/ghs_fua.php) — tested R2019A 2015 modeled polygons.
- [Geofabrik regional extracts](https://download.geofabrik.de/) / [Pyosmium processing documentation](https://docs.osmcode.org/pyosmium/latest/) / [OSM attribution guidance](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines).
- [2020 TIGER/Line Washington place archive](https://www2.census.gov/geo/tiger/TIGER2020/PLACE/tl_2020_53_place.zip) / [2020 TIGER/Line documentation](https://www2.census.gov/geo/pdfs/maps-data/data/tiger/tgrshp2020/TGRSHP2020_TechDoc.pdf).
- [OSM place mapping](https://wiki.openstreetmap.org/wiki/Place) / [OSM place boundaries](https://wiki.openstreetmap.org/wiki/Tag:boundary%3Dplace).
- [Valdez municipal extent](https://www.valdezak.gov/114/About-Valdez) / [Valdez zoning and plan analysis](https://zoningvaldez.com/wp-content/uploads/2023/04/rpt_valdez_codeanalysis_011023_fin.pdf).
- [GeoNames data downloads](https://download.geonames.org/export/dump/) and [WorldPop API documentation](https://api.worldpop.org/v3/documentation).

The native-grid prototypes used GDAL window reads, NumPy arrays and SciPy connected-component labeling/binary dilation; actual OSM nodes were read from OSM data. For reproduction use GDAL `Translate`/`-projwin` on the COG in native projected coordinates, ensure tile-to-global index mapping, overlay aligned native 1km SMOD cells on the 100m POP grid, and mask ownership at each fallback expansion. Preserve source identities, licenses and attribution (including OSM attribution/ODbL considerations when redistributing derived databases; assess compatibility before public distribution).

**December 29 reproduction:** scripts are under `early-testing/geography` in the user's repository; outputs use `early-testing/cache` (ignored by Git). Retain selected immutable regression fixtures or publish compact expected results independently of periodically replaced regional caches. The test logs and tables here are evidence from the user's runs, not independently rerun in this document-editing session.

| Script | Cache / expected result |
| --- | --- |
| `test_osm_places.py` | `osm/washington_places.csv`; 3,251 nodes |
| `test_osm_amenities.py` | `osm/washington_amenities.csv`; 47,665 tagged records |
| `test_hamlet_population.py` | `ghsl/washington_hamlet_population_2020.csv`; 1,508 rows, 73 exact zero totals |
| `test_census_osm_matching.py` | `census/washington_osm_matches.csv`; 639 Picker inputs, normalized name crosswalk |
| `test_census_boundaries.py` | `census/washington_boundary_matches_2020.csv`; 639 polygon tests |
| `test_boundary_population_centers.py` | `ghsl/wa_boundary_population_centers_2020.csv`; seven centers |
| `test_population_centers.py` / `test_truckee_population.py` | `ghsl/us_test_population_centers_2020.json`; prior cluster and combined center results |

Inputs include `osm/washington-latest.osm.pbf`, `census/washington_places.csv` (Picker export) and `census/tl_2020_53_place.zip`. GHS-POP/SMOD COG requests use the native product URLs above. Python prototypes use pyosmium, GeoPandas, rasterio, pyproj, NumPy and pandas. Source OSM snapshot timestamp/checksum was not recorded in the console logs; capture it in production runs.

The recorded experiments are design evidence, not a replacement for checked-in production regression fixtures. No production implementation, schema migration, existing Place Picker modification, or GitHub commit has been performed for this document.
