# Alternative Source Map — AquaSense AI (Phase 6)

**Component**: `frontend/src/components/AlternativeSourcesPage.tsx`

## Map Features
- Built with **React Leaflet + OpenStreetMap** centered on the selected source's coordinates (`zoom=10`).
- **Selected Source Marker**: Highlighted in blue (`#2563eb`) with selection ring.
- **Ranked Alternative Markers**: Coloured by the selected water-use category's assessment status (Green/Red/Yellow/Grey) with popups showing rank (`#1`, `#2`, ...) and Haversine distance (`km`).
- **District Boundary Policy**: Reliable district boundary GeoJSON polygons are not included in the supplied datasets and are **never invented** (`district_boundary_available: false`); same-district restriction is enforced by district attribute filtering and communicated explicitly in the UI.
