// Travel Buddy maps   Owner: Mert Yaşar
// map data comes from OpenFreeMap (free, no api key) and MapLibre draws it inside Leaflet.
// since it's drawn in the browser we can pick our own colours/fonts.
// pins, circles, popups and zoom are still plain Leaflet.

window.TBMap = (function () {
  var C = {
    land: "#F2EFE9", water: "#BFD8E6", border: "#A3B6C6", state: "#CDD5DD",
    green: "#E2EBD3", ice: "#F8FAFB", building: "#E6E1D8",
    road: "#FFFFFF", roadCase: "#DCD6CB",
    country: "#16191D", city: "#121417", town: "#2A2E33", sea: "#6585A0", halo: "#F2EFE9",
  };

  var NAME = ["coalesce", ["get", "name_en"], ["get", "name"]]; // english name, local one if missing
  var RANK = ["coalesce", ["get", "rank"], 99]; // lower rank = bigger place
  var BOLD = ["Noto Sans Bold"], REGULAR = ["Noto Sans Regular"], ITALIC = ["Noto Sans Italic"];

  function isClass(list) {
    return ["match", ["get", "class"], list, true, false];
  }
  var IS_LINE = ["==", ["geometry-type"], "LineString"];

  function road(id, classes, minzoom, color, widths) {
    return {
      id: id, type: "line", source: "omt", "source-layer": "transportation", minzoom: minzoom,
      filter: ["all", IS_LINE, isClass(classes)],
      layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": color, "line-width": ["interpolate", ["exponential", 1.5], ["zoom"]].concat(widths) },
    };
  }
  function placeNames(id, classes, minzoom, maxzoom, font, color, size) {
    return {
      id: id, type: "symbol", source: "omt", "source-layer": "place", minzoom: minzoom, maxzoom: maxzoom,
      filter: isClass(classes),
      layout: { "text-field": NAME, "text-font": font, "text-size": size, "text-max-width": 8, "symbol-sort-key": RANK },
      paint: { "text-color": color, "text-halo-color": C.halo, "text-halo-width": 1.2, "text-halo-blur": 0 },
    };
  }

  var MAJOR = ["motorway", "trunk", "primary", "secondary", "tertiary"];

  // NOTE: zooms here are maplibre zooms, 1 less than leaflet's (leaflet 11 == maplibre 10)
  var STYLE = {
    version: 8,
    glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
    sources: { omt: { type: "vector", url: "https://tiles.openfreemap.org/planet" } },
    layers: [
      { id: "land", type: "background", paint: { "background-color": C.land } },
      { id: "ice", type: "fill", source: "omt", "source-layer": "landcover", filter: isClass(["ice"]), paint: { "fill-color": C.ice } },
      { id: "green", type: "fill", source: "omt", "source-layer": "landcover", minzoom: 8, filter: isClass(["wood", "grass"]),
        paint: { "fill-color": C.green, "fill-opacity": 0.7 } },
      { id: "park", type: "fill", source: "omt", "source-layer": "park", minzoom: 8, paint: { "fill-color": C.green, "fill-opacity": 0.8 } },
      { id: "water", type: "fill", source: "omt", "source-layer": "water", filter: ["!=", ["get", "brunnel"], "tunnel"],
        paint: { "fill-color": C.water } },
      { id: "river", type: "line", source: "omt", "source-layer": "waterway", minzoom: 8, filter: ["!=", ["get", "brunnel"], "tunnel"],
        paint: { "line-color": C.water, "line-width": ["interpolate", ["exponential", 1.4], ["zoom"], 8, 0.6, 14, 3] } },
      { id: "building", type: "fill", source: "omt", "source-layer": "building", minzoom: 14, paint: { "fill-color": C.building } },

      // roads: grey casing first, white road on top
      road("road-minor-case", ["minor"], 12, C.roadCase, [12, 1, 14, 4, 18, 16]),
      road("road-major-case", MAJOR, 6, C.roadCase, [6, 0.8, 10, 2.5, 14, 9, 18, 28]),
      road("road-minor", ["minor"], 12, C.road, [12, 0.5, 14, 3, 18, 14]),
      road("road-major", MAJOR, 6, C.road, [6, 0.4, 10, 1.6, 14, 7, 18, 24]),

      { id: "state-border", type: "line", source: "omt", "source-layer": "boundary", minzoom: 4,
        filter: ["all", ["==", ["get", "admin_level"], 4], ["!=", ["get", "maritime"], 1]],
        paint: { "line-color": C.state, "line-width": 0.7, "line-dasharray": [3, 2] } },
      { id: "country-border", type: "line", source: "omt", "source-layer": "boundary",
        filter: ["all", ["==", ["get", "admin_level"], 2], ["!=", ["get", "maritime"], 1], ["!=", ["get", "disputed"], 1]],
        layout: { "line-join": "round" },
        paint: { "line-color": C.border, "line-width": ["interpolate", ["linear"], ["zoom"], 1, 0.6, 5, 1.1, 10, 1.6] } },
      { id: "disputed-border", type: "line", source: "omt", "source-layer": "boundary",
        filter: ["all", ["==", ["get", "admin_level"], 2], ["!=", ["get", "maritime"], 1], ["==", ["get", "disputed"], 1]],
        paint: { "line-color": C.border, "line-width": 1, "line-dasharray": [2, 2] } },

      // names. if two names overlap the one further down this list wins
      { id: "sea-names", type: "symbol", source: "omt", "source-layer": "water_name", filter: ["==", ["geometry-type"], "Point"],
        layout: { "text-field": NAME, "text-font": ITALIC, "text-size": ["interpolate", ["linear"], ["zoom"], 1, 10, 6, 13],
          "text-letter-spacing": 0.08, "text-max-width": 6 },
        paint: { "text-color": C.sea } },
      placeNames("village-names", ["village", "suburb"], 11, 24, REGULAR, C.town, ["interpolate", ["linear"], ["zoom"], 11, 11.5, 15, 13.5]),
      placeNames("town-names", ["town"], 7, 24, REGULAR, C.town, ["interpolate", ["linear"], ["zoom"], 7, 11.5, 12, 14]),
      placeNames("city-names", ["city"], 2, 24, REGULAR, C.city, ["interpolate", ["linear"], ["zoom"], 2, 11.5, 6, 13.5, 10, 16]),
      placeNames("country-names", ["country"], 0, 8, BOLD, C.country, ["interpolate", ["linear"], ["zoom"],
        1, ["case", ["<=", RANK, 1], 11.5, ["<=", RANK, 2], 10.5, 10],
        4, ["case", ["<=", RANK, 1], 15, ["<=", RANK, 2], 13.5, 12.5],
        7, 16]),
    ],
  };

  var ATTRIBUTION = '<a href="https://openfreemap.org" target="_blank" rel="noopener">OpenFreeMap</a> ' +
    '&copy; <a href="https://www.openmaptiles.org/" target="_blank" rel="noopener">OpenMapTiles</a> ' +
    'Data from <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>';

  // country outlines from a local file, loaded once per page.
  // they sit under the real map and only show up when it can't load (offline)
  var outline = null;
  function loadOutline() {
    if (!outline) {
      outline = fetch(window.TB_OUTLINE_URL)
        .then(function (r) { return r.json(); })
        .then(function (world) { return topojson.feature(world, world.objects.countries); })
        .catch(function () { return null; });
    }
    return outline;
  }

  function canDrawMap() {
    if (!window.maplibregl || !L.maplibreGL) return false;
    try {
      var canvas = document.createElement("canvas");
      return !!(canvas.getContext("webgl2") || canvas.getContext("webgl"));
    } catch (e) {
      return false;
    }
  }

  // escape db text before putting it in popup html
  function esc(text) {
    return String(text == null ? "" : text).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  // touchpad pinch zoom. chrome sends a pinch as a wheel event with ctrlKey,
  // so plain two finger scrolling still scrolls the page
  function addPinchZoom(map) {
    map.getContainer().addEventListener("wheel", function (e) {
      if (!e.ctrlKey) return;
      e.preventDefault(); // otherwise the browser zooms the whole page
      var step = e.deltaMode === 1 ? e.deltaY * 0.05 : e.deltaY * 0.01;
      step = Math.max(-1, Math.min(1, step)); // ctrl + mouse wheel: max 1 level per click
      map.setZoomAround(map.mouseEventToContainerPoint(e), map.getZoom() - step, { animate: false });
    }, { passive: false });
  }

  function create(el, center, zoom) {
    var map = L.map(el, { scrollWheelZoom: false, worldCopyJump: true, zoomSnap: 0, minZoom: 1, maxZoom: 18 })
      .setView(center, zoom);
    addPinchZoom(map);

    // leaflet panes: map at 200, pins at 400. outline goes under the map at 150
    map.createPane("tb-outline");
    map.getPane("tb-outline").style.zIndex = 150;
    loadOutline().then(function (countries) {
      if (!countries) return;
      L.geoJSON(countries, {
        pane: "tb-outline",
        style: { color: C.border, weight: 0.7, fillColor: C.land, fillOpacity: 1 },
        interactive: false,
      }).addTo(map);
    });

    var noted = false;
    function showOutlineOnly(layer) {
      if (layer) map.removeLayer(layer);
      if (noted) return;
      noted = true;
      var note = L.DomUtil.create("div", "tb-map-note", map.getContainer());
      note.textContent = "Map could not be loaded (no internet?). Showing country outlines.";
    }

    if (!canDrawMap()) {
      showOutlineOnly(null);
      return map;
    }

    var gl = L.maplibreGL({ style: STYLE, attributionControl: { customAttribution: ATTRIBUTION } }).addTo(map);
    var gotTiles = false;
    gl.getMaplibreMap().on("sourcedata", function (e) {
      if (e.tile) gotTiles = true;
    });
    // error before any tile arrived -> probably no internet, show the outline instead
    gl.getMaplibreMap().on("error", function () {
      if (!gotTiles) showOutlineOnly(gl);
    });
    return map;
  }

  // map pin, "is-past" makes it grey
  function pin(extraClass) {
    return L.divIcon({
      className: "",
      html: '<div class="tb-pin ' + (extraClass || "") + '"></div>',
      iconSize: [22, 22], iconAnchor: [11, 22], popupAnchor: [0, -20],
    });
  }

  return { create: create, pin: pin, esc: esc };
})();
