# React Leaflet Implementation — AquaSense AI (Phase 5)

**Component**: `frontend/src/components/KarnatakaMap.tsx`  
**Helpers**: `frontend/src/utils/mapHelpers.ts`

## 1. Map Configuration
- **Tiles**: OpenStreetMap (`https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png`) with `&copy; OpenStreetMap contributors` attribution.
- **Initial View**: Centered on Karnataka (`[14.8, 76.2]`, zoom `7`).
- **Fit-to-Karnataka**: `FitBoundsController` (`useMap()`) fits `[[11.5, 74.0], [18.6, 78.6]]` when triggered.
- **Coordinate Validation**: Every source passes `isValidKarnatakaCoordinate(lat, lon)` before rendering; missing or out-of-bounds coordinates are excluded.

## 2. Marker Clustering & Performance
- Uses `react-leaflet-cluster` (`MarkerClusterGroup` with `chunkedLoading` and `maxClusterRadius={45}`) to render all `2,342` Karnataka sources smoothly without freezing the browser.
- Clicking a marker opens a concise Leaflet `Popup` and loads full source details into `SourceInspectionPanel`.
