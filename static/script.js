"use strict";

const $ = (selector) => document.querySelector(selector);

// Complaint table: quick client-side search and status filter.
const searchBox = $("#complaintSearch");
const statusFilter = $("#statusFilter");
const complaintRows = Array.from(document.querySelectorAll("#complaintTable tbody tr"));
const emptyState = $("#emptyState");

function filterComplaints() {
  if (!searchBox || !statusFilter) return;
  const query = (searchBox.value || "").trim().toLowerCase();
  const status = statusFilter.value;
  let visible = 0;
  complaintRows.forEach((row) => {
    const matchText = (row.dataset.search || "").toLowerCase().includes(query);
    const matchStatus = status === "all" || row.dataset.status === status;
    row.hidden = !(matchText && matchStatus);
    if (!row.hidden) visible += 1;
  });
  if (emptyState) emptyState.hidden = visible !== 0;
}
if (searchBox) searchBox.addEventListener("input", filterComplaints);
if (statusFilter) statusFilter.addEventListener("change", filterComplaints);

// Switch between a source-mapped road segment and a manually entered location.
const locationMode = $("#locationMode");
const segmentSelect = $("#segmentSelect");
const roadSelect = $("#roadSelect");
const existingLocationFields = $("#existingLocationFields");
const manualLocationFields = $("#manualLocationFields");
const reportForm = $("#reportForm");

function updateLocationMode() {
  if (!locationMode) return;
  const isNew = locationMode.value === "new";
  if (existingLocationFields) existingLocationFields.hidden = isNew;
  if (manualLocationFields) manualLocationFields.hidden = !isNew;
  if (roadSelect) roadSelect.required = !isNew;
  if (segmentSelect) segmentSelect.required = !isNew;
  if (manualLocationFields) {
    manualLocationFields.querySelectorAll("input").forEach((input) => {
      input.required = isNew && ["road_name", "segment_name", "city", "district", "state", "latitude", "longitude"].includes(input.name);
    });
  }
}
if (locationMode) {
  locationMode.addEventListener("change", updateLocationMode);
  updateLocationMode();
}

// Pre-fill an assessment only when the selected segment already has recorded values.
function filterSegmentsForRoad(keepCurrent = false) {
  if (!roadSelect || !segmentSelect) return;
  const roadId = roadSelect.value;
  Array.from(segmentSelect.options).forEach((option) => {
    if (!option.value) return;
    option.hidden = Boolean(roadId && option.dataset.roadId !== roadId);
  });
  if (!keepCurrent || (segmentSelect.selectedOptions[0] && segmentSelect.selectedOptions[0].hidden)) {
    segmentSelect.value = "";
    const trafficField = $("#trafficDensity");
    const nearField = $("#nearSensitive");
    if (trafficField) trafficField.value = "";
    if (nearField) nearField.value = "";
  }
}
if (roadSelect) roadSelect.addEventListener("change", () => filterSegmentsForRoad(false));

if (segmentSelect) {
  segmentSelect.addEventListener("change", () => {
    const option = segmentSelect.options[segmentSelect.selectedIndex];
    const traffic = option ? option.dataset.traffic : "";
    const near = option ? option.dataset.near : "";
    const trafficField = $("#trafficDensity");
    const nearField = $("#nearSensitive");
    if (trafficField) trafficField.value = traffic || "";
    if (nearField) nearField.value = near || "";
  });
}

const reportDepartment = $("#reportDepartment");
const reportOfficer = $("#reportOfficer");
if (reportDepartment && reportOfficer) {
  reportDepartment.addEventListener("change", () => {
    if (!reportDepartment.value) reportOfficer.value = "";
  });
}

// Escape user/source text before it is placed inside a Leaflet popup.
function escapeHTML(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
}

const mapCount = $("#mapCount");
const mapElement = $("#map");
const mapEmpty = $("#mapEmpty");
const offlineElement = $("#offlineMap");
const priorityFilter = $("#priorityFilter");
const mapStatusFilter = $("#mapStatusFilter");
let roadMap = null;
let markerLayer = null;
let offlinePoints = [];

function markerColor(point) {
  if (point.priority === "High") return "#c13f35";
  if (point.priority === "Medium") return "#e18b2d";
  if (point.priority === "Low") return "#31835d";
  return "#77828a";
}

function popupContent(point) {
  const historicalText = point.historical ? "Historical BBMP record" : (point.status || "Status not recorded");
  const risk = point.risk_score === null ? "Not calculated (source inputs missing)" : `${point.risk_score}/100`;
  const priority = point.priority || "Not assigned";
  const repeat = point.repeat_damage ? `Yes — previous repair #${point.previous_repair_id}` : "No qualifying verified repair match";
  const sourceLine = point.historical ? `<div class="map-popup-row"><strong>Source ID:</strong> ${escapeHTML(point.source_id)}</div><div class="map-popup-row"><strong>Source status:</strong> ${escapeHTML(point.source_status || "Not recorded")}</div>` : "";
  const healthLabel = point.health_score === null ? "Not available (no live records)" : `${point.health_score}/100`;
  const chooseButton = point.segment_id !== null ? `<button class="map-select-button" type="button" data-select-segment="${point.segment_id}" data-road-id="${point.road_id}">Use this road segment in report</button>` : "";
  return `<div class="map-popup-title">${escapeHTML(point.road_name)}</div>
    <div class="map-popup-row"><strong>Segment:</strong> ${escapeHTML(point.segment_name)}</div>
    <div class="map-popup-row"><strong>Damage:</strong> ${escapeHTML(point.category)}</div>
    <div class="map-popup-row"><strong>Risk:</strong> ${escapeHTML(risk)}</div>
    <div class="map-popup-row"><strong>Priority:</strong> ${escapeHTML(priority)}</div>
    <div class="map-popup-row"><strong>Status:</strong> ${escapeHTML(historicalText)}</div>
    <div class="map-popup-row"><strong>Road health:</strong> ${escapeHTML(healthLabel)} (project score)</div>
    <div class="map-popup-row"><strong>Repeat damage:</strong> ${escapeHTML(repeat)}</div>
    <div class="map-popup-row"><strong>Reported:</strong> ${escapeHTML(point.date_reported || "Not recorded")}</div>
    ${sourceLine}${chooseButton}`;
}

function drawOfflineMap(points) {
  if (!offlineElement) return;
  if (!points.length) {
    offlineElement.hidden = true;
    if (mapElement) mapElement.hidden = true;
    if (mapEmpty) mapEmpty.hidden = false;
    return;
  }
  offlineElement.hidden = false;
  if (mapElement) mapElement.hidden = true;
  if (mapEmpty) mapEmpty.hidden = true;
  const svg = $("#offlineSvg");
  if (!svg) return;
  const width = 900;
  const height = 430;
  const pad = 30;
  svg.innerHTML = "";
  // A restrained grid and connecting guide-lines make the fallback legible as a schematic.
  for (let x = 1; x <= 8; x += 1) {
    const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
    line.setAttribute("x1", (width / 9) * x); line.setAttribute("x2", (width / 9) * x);
    line.setAttribute("y1", "0"); line.setAttribute("y2", String(height));
    line.setAttribute("stroke", "#e0e6de"); line.setAttribute("stroke-width", "1"); svg.appendChild(line);
  }
  for (let y = 1; y <= 3; y += 1) {
    const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
    line.setAttribute("x1", "0"); line.setAttribute("x2", String(width));
    line.setAttribute("y1", (height / 4) * y); line.setAttribute("y2", (height / 4) * y);
    line.setAttribute("stroke", "#e0e6de"); line.setAttribute("stroke-width", "1"); svg.appendChild(line);
  }
  if (!points.length) return;
  const lats = points.map((p) => Number(p.lat));
  const lons = points.map((p) => Number(p.lon));
  const minLat = Math.min(...lats); const maxLat = Math.max(...lats);
  const minLon = Math.min(...lons); const maxLon = Math.max(...lons);
  const latRange = Math.max(maxLat - minLat, 0.01);
  const lonRange = Math.max(maxLon - minLon, 0.01);
  points.forEach((point) => {
    const cx = pad + ((Number(point.lon) - minLon) / lonRange) * (width - pad * 2);
    const cy = height - pad - ((Number(point.lat) - minLat) / latRange) * (height - pad * 2);
    const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    circle.setAttribute("cx", String(cx)); circle.setAttribute("cy", String(cy));
    circle.setAttribute("r", point.historical ? "2.1" : "4.5");
    circle.setAttribute("fill", markerColor(point)); circle.setAttribute("fill-opacity", point.historical ? "0.55" : "0.95");
    const title = document.createElementNS("http://www.w3.org/2000/svg", "title");
    title.textContent = `${point.road_name} — ${point.category}`;
    circle.appendChild(title); svg.appendChild(circle);
  });
}

function showLeafletMap(points) {
  if (!points.length) {
    if (mapElement) mapElement.hidden = true;
    if (offlineElement) offlineElement.hidden = true;
    if (mapEmpty) mapEmpty.hidden = false;
    return;
  }
  if (!window.L || !mapElement) {
    drawOfflineMap(points);
    return;
  }
  if (offlineElement) offlineElement.hidden = true;
  if (mapEmpty) mapEmpty.hidden = points.length > 0;
  mapElement.hidden = false;
  if (!roadMap) {
    // Start at India level only until the first data response arrives. The actual
    // report coordinates below determine the useful initial view.
    roadMap = L.map(mapElement, { preferCanvas: true }).setView([22.2, 79.0], 5);
    const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
    });
    let tileErrors = 0;
    tiles.on("tileerror", () => {
      tileErrors += 1;
      if (tileErrors >= 6) drawOfflineMap(offlinePoints);
    });
    tiles.addTo(roadMap);
    markerLayer = L.layerGroup().addTo(roadMap);
  }
  markerLayer.clearLayers();
  if (!points.length) {
    roadMap.setView([22.2, 79.0], 5);
    roadMap.invalidateSize();
    return;
  }
  const canvasRenderer = L.canvas({ padding: 0.5 });
  const visibleLocations = [];
  points.forEach((point) => {
    const latitude = Number(point.lat);
    const longitude = Number(point.lon);
    if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) return;
    visibleLocations.push([latitude, longitude]);
    const marker = L.circleMarker([latitude, longitude], {
      renderer: canvasRenderer,
      // The BBMP historical points are dense. Small, translucent dots keep
      // nearby reports visible without turning the map into one solid patch.
      radius: point.historical ? 2.8 : 6,
      color: markerColor(point), fillColor: markerColor(point),
      weight: 1, fillOpacity: point.historical ? 0.72 : 0.92
    });
    marker.bindPopup(popupContent(point), { maxWidth: 270 });
    markerLayer.addLayer(marker);
  });
  // The imported records are clustered around Bengaluru, not spread across
  // India. Fit the view to database coordinates so users can actually see them.
  if (visibleLocations.length === 1) {
    roadMap.setView(visibleLocations[0], 13);
  } else if (visibleLocations.length > 1) {
    const bounds = L.latLngBounds(visibleLocations);
    if (bounds.isValid()) roadMap.fitBounds(bounds, { padding: [28, 28], maxZoom: 12 });
  }
  roadMap.invalidateSize();
}

async function loadMapData() {
  if (!mapCount) return;
  const p = priorityFilter ? priorityFilter.value : "all";
  const s = mapStatusFilter ? mapStatusFilter.value : "all";
  mapCount.textContent = "Loading points from SQLite…";
  try {
    const response = await fetch(`/api/map-data?priority=${encodeURIComponent(p)}&status=${encodeURIComponent(s)}`);
    if (!response.ok) throw new Error("Could not load map records");
    const data = await response.json();
    offlinePoints = Array.isArray(data.points) ? data.points : [];
    const historical = offlinePoints.filter((point) => point.historical).length;
    const live = offlinePoints.length - historical;
    mapCount.textContent = `${offlinePoints.length.toLocaleString()} locations · ${historical.toLocaleString()} historical · ${live.toLocaleString()} new reports`;
    showLeafletMap(offlinePoints);
  } catch (error) {
    console.error("RoadSathi map loading failed:", error);
    mapCount.textContent = "Could not load map locations. Check that the Flask app is running, then refresh.";
    drawOfflineMap(offlinePoints);
  }
}

if (priorityFilter) priorityFilter.addEventListener("change", loadMapData);
if (mapStatusFilter) mapStatusFilter.addEventListener("change", loadMapData);

// A map popup can preselect a known segment in the new-report form.
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-select-segment]");
  if (!button || !segmentSelect || !locationMode) return;
  locationMode.value = "existing";
  updateLocationMode();
  if (roadSelect) {
    roadSelect.value = button.dataset.roadId || "";
    filterSegmentsForRoad(false);
  }
  segmentSelect.value = button.dataset.selectSegment;
  segmentSelect.dispatchEvent(new Event("change"));
  const report = $("#report");
  if (report) report.scrollIntoView({ behavior: "smooth", block: "start" });
});

loadMapData();


// A phone can open its rear camera directly; desktop browsers still allow file selection.
// Show a local preview and reject oversized files before upload.
document.querySelectorAll('input[type="file"][data-photo-preview]').forEach((input) => {
  input.addEventListener('change', () => {
    const preview = document.getElementById(input.dataset.photoPreview);
    const file = input.files && input.files[0];
    if (!preview) return;
    if (!file) { preview.hidden = true; preview.removeAttribute('src'); return; }
    const extension = (file.name.split(".").pop() || "").toLowerCase();
    const validType = /^image\/(jpeg|png|webp)$/.test(file.type) || ["jpg", "jpeg", "png", "webp"].includes(extension);
    if (!validType) {
      input.value = "";
      preview.hidden = true;
      alert("Please choose a JPG, PNG or WEBP image.");
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      input.value = "";
      preview.hidden = true;
      alert("The image must be 5 MB or smaller.");
      return;
    }
    preview.src = URL.createObjectURL(file);
    preview.hidden = false;
  });
});

// Select a new location by GPS or by clicking the small map.
const currentLocationButton = $("#useCurrentLocation");
const locationMessage = $("#locationMessage");
const latitudeInput = $("#reportLatitude");
const longitudeInput = $("#reportLongitude");
let locationPicker = null;
let locationPin = null;

function setLocationPin(latitude, longitude, zoom = 16) {
  if (!Number.isFinite(latitude) || !Number.isFinite(longitude) || latitude < -90 || latitude > 90 || longitude < -180 || longitude > 180) {
    if (locationMessage) locationMessage.textContent = "That location is not valid. Please try again.";
    return;
  }
  if (locationMode && locationMode.value !== "new") {
    locationMode.value = "new";
    updateLocationMode();
    initialiseLocationPicker();
    window.setTimeout(() => locationPicker && locationPicker.invalidateSize(), 150);
  }
  if (latitudeInput) latitudeInput.value = latitude.toFixed(6);
  if (longitudeInput) longitudeInput.value = longitude.toFixed(6);
  if (locationPicker && window.L) {
    if (!locationPin) locationPin = L.marker([latitude, longitude]).addTo(locationPicker);
    else locationPin.setLatLng([latitude, longitude]);
    locationPicker.setView([latitude, longitude], zoom);
  }
  if (locationMessage) locationMessage.textContent = `Location selected: ${latitude.toFixed(5)}, ${longitude.toFixed(5)}. Fill in the road/landmark and area below.`;
}

function initialiseLocationPicker() {
  const mapNode = $("#locationPickerMap");
  if (!mapNode || locationPicker) return;
  if (!window.L) {
    mapNode.textContent = "The map preview is unavailable right now. Use the GPS button or enter latitude and longitude below.";
    mapNode.classList.add("map-unavailable");
    return;
  }
  locationPicker = L.map(mapNode, { scrollWheelZoom: false }).setView([12.9716, 77.5946], 11);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
  }).addTo(locationPicker);
  locationPicker.on("click", (event) => setLocationPin(event.latlng.lat, event.latlng.lng));
  window.setTimeout(() => locationPicker.invalidateSize(), 120);
}

if (locationMode) {
  locationMode.addEventListener("change", () => {
    if (locationMode.value === "new") {
      initialiseLocationPicker();
      window.setTimeout(() => locationPicker && locationPicker.invalidateSize(), 150);
    }
  });
  if (locationMode.value === "new") initialiseLocationPicker();
}

if (currentLocationButton) {
  currentLocationButton.addEventListener("click", () => {
    if (!navigator.geolocation) {
      if (locationMessage) locationMessage.textContent = "This browser does not provide location access. Tap the map or enter coordinates manually.";
      return;
    }
    currentLocationButton.disabled = true;
    currentLocationButton.textContent = "Finding location…";
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLocationPin(position.coords.latitude, position.coords.longitude, 17);
        currentLocationButton.disabled = false;
        currentLocationButton.textContent = "Use my current location";
      },
      (error) => {
        const detail = error.code === 1 ? "Location permission was denied." : "Could not read your location.";
        if (locationMessage) locationMessage.textContent = `${detail} Tap the map or enter coordinates manually.`;
        currentLocationButton.disabled = false;
        currentLocationButton.textContent = "Try current location again";
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 }
    );
  });
}

[latitudeInput, longitudeInput].forEach((input) => {
  if (input) input.addEventListener("change", () => {
    const latitude = Number(latitudeInput && latitudeInput.value);
    const longitude = Number(longitudeInput && longitudeInput.value);
    if (latitudeInput.value && longitudeInput.value) setLocationPin(latitude, longitude, 16);
  });
});

// Give the reporter an immediate estimate; Flask recalculates and saves the authoritative score.
const riskForm = $("#reportForm");
if (riskForm) {
  const scoreBox = document.createElement("div");
  scoreBox.className = "risk-preview";
  scoreBox.setAttribute("aria-live", "polite");
  scoreBox.textContent = "Choose the safety details to preview the report priority.";
  const formBottom = riskForm.querySelector(".form-bottom");
  if (formBottom) riskForm.insertBefore(scoreBox, formBottom);
  const updateRiskPreview = () => {
    const severity = Number(riskForm.elements.severity?.value || 0);
    const traffic = Number(riskForm.elements.traffic_density?.value || 0);
    const sensitive = riskForm.elements.near_sensitive_place?.value;
    const accident = riskForm.elements.previous_accident?.value;
    if (!severity || !traffic || sensitive === "" || accident === "") {
      scoreBox.textContent = "Choose the safety details to preview the report priority.";
      return;
    }
    const score = Math.min(100, severity * 12 + traffic * 5 + (sensitive === "1" ? 10 : 0) + (accident === "1" ? 15 : 0));
    const priority = score >= 75 ? "High" : score >= 50 ? "Medium" : "Low";
    scoreBox.textContent = `Estimated risk score: ${score}/100 · ${priority} priority. The server recalculates this when you submit.`;
  };
  ["severity", "traffic_density", "near_sensitive_place", "previous_accident"].forEach((field) => {
    riskForm.elements[field]?.addEventListener("change", updateRiskPreview);
  });
}
