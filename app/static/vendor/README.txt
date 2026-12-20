Third-party files used by the maps (copied from npm):
- leaflet/leaflet.js, leaflet/leaflet.css   Leaflet 1.9.4, BSD-2-Clause license, https://leafletjs.com
- maplibre/maplibre-gl.js, maplibre-gl.css  MapLibre GL JS 5.24.2, BSD-3-Clause license (LICENSE-maplibre-gl.txt),
                                            https://maplibre.org (only the "sourceMappingURL" comment line was removed)
- maplibre/leaflet-maplibre-gl.js           @maplibre/maplibre-gl-leaflet 0.1.4, ISC license (LICENSE-maplibre-gl-leaflet.txt)
- topojson-client.min.js                    topojson-client 3, ISC license
- countries-110m.json                       world-atlas 2 (Natural Earth, public domain), ISC license
The map itself is drawn from OpenFreeMap vector tiles over the internet (tiles.openfreemap.org: free, no API key,
OpenStreetMap data). Colours and fonts are set in app/static/map.js. The attribution text in the corner must stay.
