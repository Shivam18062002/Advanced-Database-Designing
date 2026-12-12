# Screenshots

VS Code terminal output from **Terminal > Run Task > 3. Run the full project (MongoDB)**,
run on December 12, 2026 against MongoDB 8.0.40 on Windows.

| File | What it shows |
|---|---|
| `01_validation_part1.png` | Step 1: coordinate order, boundary structure, Kent MultiPolygon check |
| `02_validation_part2.png` | Step 1: independent Shapely containment check, distance to nearest edge |
| `03_connection_and_load.png` | Steps 2-3: connection, indexes, stored documents identical to the files |
| `04_text_vs_city_queries.png` | Step 4: text queries (2 Akron, 3 Kent) vs. `$geoWithin` city queries (1 each) |
| `05_county_zcta_reverse_lookup.png` | Step 4: county and ZCTA queries, `$geoIntersects` reverse lookup |
| `06_classification_aggregation.png` | Step 5: classification table and aggregation summaries |
| `07_query_plans.png` | Step 6: `explain()` plans, index scans vs. a forced collection scan |
