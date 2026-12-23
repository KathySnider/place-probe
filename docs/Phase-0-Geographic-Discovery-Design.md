# Phase 0 — Geographic Discovery and Population Geography

**Project:** New project (Place Probe)  
**Status:** Initial design approved in discussion; experimental components tested; production implementation pending  
**Date:** 2026-12-20  
**Scope:** Standalone geographic foundation for a future place-discovery application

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

Phase 0 does **not** implement climate collection, scoring, user-facing search, residential walkability, socioeconomic integrations or town history. It creates the necessary inputs for those later features. Place Probe is a candidate-generation tool, not a substitute for investigating a community in person.

## 2. Fundamental decisions

1. **Discover named communities first.** OpenStreetMap (OSM) is the initial source of place identity. Do not treat every population cluster as a town.
2. **Separate named town identity from settlement geography.** A populated area can contain one or more named communities, or none. A town has a single primary populated-area reference in the initial model. The primary relation does not imply political inclusion.
3. **Preserve both kinds of location.** OSM town-center coordinates describe a perceived community center. Population cells describe where people are estimated to live. A population-weighted center is useful as a summary, not as a replacement for the distribution.
4. **Use physical settlement boundaries, not municipal boundaries.** Adjacent communities may form one populated area despite separate governments. A municipality may contain disconnected residential areas that should remain separate. Do not expand an area merely to reproduce a Census population total.
5. **One cell, at most one owner per compatible geographic snapshot.** Enforce this in the database, not merely in matching code. Unknown or unclaimed cells can exist without an assignment.
6. **Reuse existing geographic information.** A town already associated with a valid area need not trigger another population lookup. Reuse an existing area's population and future climate data when a second town is associated with it.
7. **Keep source data and derived data.** Retain the population cells, dataset versions, coordinates, resolution, land fractions, settlement classes, assignment method and relevant intermediate results. Density is descriptive, not a value judgment.
8. **Unknown is not zero.** NoData, failed queries, absent classifications, estimated population zero, unassigned cells and unresolved town identities are distinct states.
9. **Resolve geography before downstream fetches.** Do not obtain climate, amenities, demographics or other user-facing data for unresolved towns.
10. **Do not filter towns during discovery based on one user's preferences.** Population size, urban/rural status, metro membership, density and future criteria are selectable search filters or weights, not reasons to discard a valid town.
11. **Use global geographic sources as the primary foundation.** Country-specific sources such as the US Census remain useful for regional demographics, housing, income and validation; they are not authoritative for the inhabited area or downtown location.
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
| [US Census](https://www.census.gov/) and future country-specific sources | Regional socioeconomic data, external IDs and cross-checks | Administrative populations and center coordinates can differ greatly from physical settlements. |
| [WorldPop](https://www.worldpop.org/) | Optional independent-model comparison for population geography | Estimates can differ greatly from GHS-POP, and the two products are not necessarily independent of underlying census information. |

### Coordinate rules

- Perform GHS-SMOD connectivity and GHS-POP membership in their original World Mollweide equal-area grid (ESRI:54009), using the native geotransform, grid indices and product resolution. (Mollweide is an equal-area map projection that preserves geographic area but distorts distances and shapes, making it useful for population density calculations but not for measuring ground distances. It is used by Copernicus.)
- Convert OSM WGS84 (EPSG:4326) coordinates into the appropriate grid CRS for point-to-cell lookup. Convert derived centers or polygons back to WGS84 for display and other providers.
- Do not assume that the WGS84 30-arc-second SMOD or 3-arc-second POP product retains exactly the same cell classifications/connectivity at a town-center point. Valdez demonstrated this difference.
- Mollweide preserves area, not local distance. Use geodesic distance or an appropriate local metric projection where physical distances matter; grid-distance heuristics must be labeled as such. (Mollweide is an equal-area map projection that preserves geographic area but distorts distances and shapes, making it useful for population density calculations but not for measuring ground distances. It is used by Copernicus.)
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
- Future town-specific amenities/walkability and socioeconomic data belong to separate downstream tables; area-level climate does not need to be duplicated per town.

Discover settlement-type OSM elements (cities, towns, villages, hamlets and other genuinely relevant named populated communities). Suburbs, neighborhoods, localities and isolated dwellings require a clear inclusion/deduplication policy; do not treat all OSM place nodes as independent towns. Handle the same named place represented by a node and relation/way as one community where verified. Name alone is not a unique key.

If several towns share an area, use the combined area population for the user's settlement-size criteria; retain individual town names and centers for future walkability results. Do not invent a town-specific population by dividing the shared cluster arbitrarily.

### 4.5 Administrative work queue — `unresolved_towns`

Do not insert an unvalidated place in the active valid-town table. Use an administrative queue for known named places whose geographic association could not be established.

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
  B -->|No| C[Verify name and OSM center]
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
  L --> M[Eligible for later downstream processing]
```

### 5.1 Identify the town and reuse existing results

Process OSM discoveries independently of a user search. Use the external object identity plus corroborating information to detect existing towns and potential duplicates. If an existing association remains valid for the active regional snapshot, reuse it. Missing/failed OSM data should not automatically remove a known town. If the center is inconsistent, investigate instead of silently substituting the closest named place.

An existing area containing the verified center can also be reused. This applies to both SMOD-derived and previously accepted fallback areas. If two areas appear to contain the same cell, treat that as an invariant violation.

### 5.2 Direct containment (primary method)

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
6. Retain previous versions and their membership/history; update future check scheduling. Requeue ambiguous identities for review while preserving previous accepted results as appropriate, clearly marked stale where needed.

A region boundary is a processing convenience, not a settlement boundary. A cross-region settlement must be reconciled before publish; use joint refresh or a consistent snapshot reference. Do not allow older and newer cell observations of the same physical location to become simultaneous owners in one active view. Concurrency-safe transactions and explicit idempotent run states are essential. Exact lock scope, region partition, lineage policy and historical retention costs remain implementation work.

## 7. Experimental evidence (2026-12-20)

These are exploratory calculations from downloaded 2020 GHS-POP/GHS-SMOD R2023A data, not official municipal population statistics, and not a statistically representative validation sample. Native-grid runs supersede the earlier WGS84 classification where they differ. Some preliminary Washington and Alaska test coordinates were from the existing Place Picker cache; Duvall, Skagway, Haines, Valdez, Sitka, Clinton, Columbia Beach, Coupeville, Langley and Roslyn were independently checked against OSM place nodes during the investigation. No production code or DB was changed.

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
| Woodinville, WA | Large connected urban geography and modeled Seattle metro membership; component must not truncate at acquisition seam |

Synthetic tests: zero population vs NoData; single-cell/empty cluster; exact grid boundaries; diagonal adjacency; touching distinct area owners; ambiguous OSM/GeoNames identity; duplicate node/relation; overlapping tile ingest; split across region boundary; stale/failed provider; repeat discovery; concurrent claim; dataset revision and mixed-epoch guard; atomic publish failure; merge/split lineage; land-denominator edge cases; correct weighted centroid and units.

Initial acceptance goals:

- Stable repeat discovery and idempotent ingest.
- Exactly one owner per assigned cell in an active compatible snapshot; no orphaned valid town or silent overlap.
- Reproducible totals and recorded provenance for every accepted area.
- Confirmed known cases above without Census center dependency and without false cluster merges.
- Do not publish incomplete, truncated or ambiguous clusters as validated.
- Unresolved places require no downstream fetches; previous valid data remains available on failed refresh.
- Track discovery counts: new/known towns, automatic matches by method, created/reused areas, counts and rate unresolved by country/region/reason, failures, and algorithm version. A high investigation rate is a systemic quality signal, not an instruction to manually fix every town.
- Validate on additional geographies before claiming global readiness. The initial tests are small and concentrated in AK/WA.

## 9. Implementation sequence

1. Design the new DB and choose spatial storage/partitioning approach; implement version and identity constraints.
2. Create native-grid regional acquisition/cache layer with reusable provider metadata; verify projection, global indices, alignment and missing values.
3. Implement incremental OSM named-place discovery and deduplication.
4. Implement existing area reuse and native SMOD direct containment with cross-window completeness and transactional cell assignment.
5. Implement boundary association and record its evidence.
6. Implement protected GHS-POP fallback and tune its gap/density criteria; retain candidate diagnostics.
7. Calculate population, density, centroid, metro overlap and versioned area facts.
8. Implement the unresolved queue and admin review states; add reprocessing, statistics and regression tests.
9. Implement staged regional refresh, coherent publication, cross-region conflict resolution and historical retention.
10. Validate against larger US samples plus representative Canada/Europe settlements (including rural, coastal, island, mountain and dense multi-town clusters) before expansion.

## 10. Open design decisions

- Final project name (owner will choose).
- Physical DB schema, spatial extensions, index/partition design, materialization granularity and source-tile cache retention.
- Final OSM place types and treatment of neighborhoods/suburbs, duplicate objects, places with no mapped center, and fallback/GeoNames authority.
- Confidence and gap/density thresholds, fine-scale water/terrain handling, neighborhood connectivity, and detection of thin bridges or unsafe cluster growth.
- Extent refinement of SMOD boundaries independent of identity matching, including how to treat nearby unassigned fringe and gap cells.
- Matching/refresh policy where towns lie in multiple disjoint areas, clusters straddle borders, or updates change the area relationship.
- Stable area and town identity across changes; versioned membership and split/merge lineage.
- Current global FUA product alternatives/coverage; behavior when metro data are stale or absent.
- Regional socioeconomic matching, population growth trends and additional metrics.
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
- [OSM place mapping](https://wiki.openstreetmap.org/wiki/Place) / [OSM place boundaries](https://wiki.openstreetmap.org/wiki/Tag:boundary%3Dplace).
- [Valdez municipal extent](https://www.valdezak.gov/114/About-Valdez) / [Valdez zoning and plan analysis](https://zoningvaldez.com/wp-content/uploads/2023/04/rpt_valdez_codeanalysis_011023_fin.pdf).
- [GeoNames data downloads](https://download.geonames.org/export/dump/) and [WorldPop API documentation](https://api.worldpop.org/v3/documentation).

The native-grid prototypes used GDAL window reads, NumPy arrays and SciPy connected-component labeling/binary dilation; actual OSM nodes were read from OSM data. For reproduction use GDAL `Translate`/`-projwin` on the COG in native projected coordinates, ensure tile-to-global index mapping, overlay aligned native 1km SMOD cells on the 100m POP grid, and mask ownership at each fallback expansion. Preserve source identities, licenses and attribution (including OSM attribution/ODbL considerations when redistributing derived databases; assess compatibility before public distribution).

The recorded experiments are design evidence, not a replacement for checked-in production regression fixtures. No production implementation, schema migration, existing Place Picker modification, or GitHub commit has been performed for this document.

## Appendix B — Elevation during priming (2026-12-22)

**Decision:** Phase 0 now acquires elevation as part of geographic priming, before any climate collection. This extends the original scope only to static terrain information; climate acquisition, correction, scoring and presentation remain Phase 1 or later. The population/ownership, settlement classification, town identity and administrative-review algorithms above are unchanged.

### B.1 Source and interpretation

- Prefer Copernicus DEM GLO-30 (nominal 30 m) where publicly available; use GLO-90 (nominal 90 m) to fill genuine coverage gaps. Record which product and release supplied each value. Resolution varies geographically; do not imply 30 m resolution for GLO-90 or for the resulting population-cell summaries.
- Copernicus DEM is a digital **surface** model, not strictly bare-earth elevation: buildings, vegetation and other surface features can bias individual samples. The provider's published absolute vertical accuracy specification is <4 m (90% linear error), not a uniform guarantee for every pixel or terrain type.
- Preserve the vertical datum (EGM2008 orthometric heights for these products), horizontal CRS/grid, units (meters), resolution, source release, masks/NoData and sampling method. Do not confuse ellipsoidal heights with orthometric heights or legitimate zero/negative elevations with missing data.
- [Copernicus DEM product and access documentation](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM); [combined 30/90 m product documentation](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM.html); [AWS public COG access](https://registry.opendata.aws/copernicus-dem/). Verify release, coverage and applicable attribution/license before redistribution; add the required acknowledgment to README when the exact production release is selected.

### B.2 Acquisition and logical data model

Acquire only DEM windows intersecting the cells being processed, reusing tiles across nearby cells/areas. Reproject or transform the native cell geometry into the DEM's CRS correctly; do not equate GHSL Mollweide grid indices with geographic DEM indices. Mask invalid and water pixels when estimating residential terrain. Retain the fraction of valid land sampled; a missing/ambiguous coastal tile must not silently become zero elevation.

For each inhabited population cell retain representative elevation (initial candidate: median valid land-surface height), minimum and maximum elevation, valid sample/coverage information, DEM version, source resolution, vertical datum, method/version and actual fetched_at. These can be a versioned cell-terrain table keyed to the stable cell geometry, rather than duplicated in every population epoch. Fine-scale population locations within a cell are unknown, so the statistic is a representative terrain estimate, not the exact population-weighted elevation inside that cell. Test the choice of cell median versus other estimators before finalizing.

For each populated area/version derive:

- population-weighted mean and median of the representative elevations of inhabited cells;
- range of elevations across inhabited cells (distinguish range of cell representatives from true sampled surface extrema);
- valid population coverage and provenance of the contributing cell terrain;
- optional population-weighted spread/percentiles if useful for subsequent user criteria.

Exclude geometric gap cells with zero estimated population from population-weighted terrain metrics. Do not mix unknown population/elevation into a zero denominator. Store separate elevation for the validated OSM town center if useful for walkability; do not substitute it for residential elevation. Surrounding terrain and slope can be separate optional facts later.

### B.3 Refresh and downstream use

- Elevation is relatively static. Do not schedule routine annual or daily refetches simply because a climate/population worker runs. Re-evaluate on a relevant improved DEM release, corrected geometry, known terrain change, or missing/invalid sample; recompute area aggregates on population/membership change using cached compatible cell heights. Retain old valid estimates and provenance until a replacement validates.
- Store derived statistics, not a duplicate global DEM in PostgreSQL. Use a bounded tile cache outside the DB if beneficial. No climate-specific API calls are made during priming.
- Phase 1 receives residential coordinates, cell heights and population weights; it selects climate cells and applies a documented correction where needed. Requested target elevation and model native grid elevation are separate facts. A population-weighted centroid alone does not solve mountainous or coastal representation problems.
- Geographic identity can be valid while elevation is missing. Flag terrain availability rather than rejecting an otherwise resolved town; later climate selection must explicitly handle missing height. Preserve existing unresolved-town rules.

### B.4 Validation and acceptance

Compare representative elevations at known low-elevation coastal sites (Skagway Airport 7.4 m, Dunstaffnage 3 m, Nairn station 23 m after 1998), inland valleys (Braemar historical station 339 m, switched to 327 m in 2005), islands, steep terrain and negative/zero elevations. Station height is a point benchmark, not a residential-area ground-truth value. Validate CRS/vertical datum, coast masking, missing tiles and 30/90 m fallback, cross-tile consistency, population-weighted aggregate calculations and membership refresh. Test bounded acquisition and record actual release/coverage and validation method.

**Status:** Elevation priming is approved; specific DEM sampling and schema implementation remain to be validated. See [Phase 1 working design](Phase-1-Climate-Working-Design.md) for the climate experiments motivating this addition.
