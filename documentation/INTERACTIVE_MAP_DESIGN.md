# Interactive Karnataka Map Design — AquaSense AI (Phase 5)

## 1. Layout & Visual Architecture
- **Page Heading**: `Karnataka Water Quality Map`
- **Live Sync Header**: Displays active `Dataset v<N>`, last synchronization timestamp, and SSE connection status (`Live Sync Active` / `Sync Polling Idle`).
- **Distinguished KPI Counters**:
  - `Total Observations`: `2,342`
  - `Unique Composite Sources`: `2,342`
  - `Unique Station Names`: `2,311`
  - `Filtered Markers Shown`: Dynamic count matching active filters.
- **Filter Bar (`MapFiltersBar.tsx`)**:
  - Search by station name or composite `source_id`
  - District filter (dynamically populated from backend)
  - Water-type filter (`Groundwater`, `Surface water`, `Suspended sediments`)
  - Agency filter (`CGWB`, `CPCB`, `CWC`)
  - Water-use category selector (`drinking_water`, `domestic_non_drinking`, `agricultural_irrigation`, `aquatic_life`)
  - Assessment-status filter
  - `Fit to Karnataka` and `Reset Filters` actions.
- **Responsive Grid**: Desktop (`lg:grid-cols-12`) places the map (`col-span-8`) beside the `SourceInspectionPanel` (`col-span-4`); Tablet/Mobile stacks them cleanly.

## 2. Marker Colour Encoding & Legend
Marker colours reflect **only** the selected water-use category's Phase 3 assessment status:
- **Green (`#16a34a`)**: `Meets configured criteria`
- **Red (`#dc2626`)**: `Exceeds configured criteria`
- **Yellow (`#eab308`)**: `Insufficient data`
- **Grey (`#64748b`)**: `Criteria not configured` (always grey for `domestic_non_drinking`)
