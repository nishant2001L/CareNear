let map = null;
let userMarker = null;
let hospitalMarkers = [];

let userLat = 14.4580;
let userLng = 79.9860;

function initMap() {
    map = L.map('map').setView([userLat, userLng], 13);

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19,
        attribution: 'Leaflet | © OpenStreetMap contributors'
    }).addTo(map);

    updateGPSBadge(userLat, userLng);

    if (navigator.geolocation) {
        navigator.geolocation.getCurrentPosition(
            (position) => {
                userLat = position.coords.latitude;
                userLng = position.coords.longitude;
                updateGPSBadge(userLat, userLng);
                map.setView([userLat, userLng], 13);
                addUserMarker(userLat, userLng);
            },
            () => {
                addUserMarker(userLat, userLng);
            }
        );
    } else {
        addUserMarker(userLat, userLng);
    }
}

function updateGPSBadge(lat, lng) {
    document.getElementById('gps-display').innerText = `GPS: ${lat.toFixed(3)}, ${lng.toFixed(3)}`;
}

function addUserMarker(lat, lng) {
    if (userMarker) map.removeLayer(userMarker);
    userMarker = L.marker([lat, lng])
        .addTo(map)
        .bindPopup('<b>Your Current Location</b>')
        .openPopup();
}

function clearHospitalMarkers() {
    hospitalMarkers.forEach(m => map.removeLayer(m));
    hospitalMarkers = [];
}

function displayHospitalsOnMap(hospitals) {
    clearHospitalMarkers();
    if (!hospitals || hospitals.length === 0) return;

    let bounds = L.latLngBounds();
    bounds.extend([userLat, userLng]);

    hospitals.forEach((h, idx) => {
        let mapsUrl = `https://www.google.com/maps/dir/?api=1&destination=${h.lat},${h.lng}`;
        let popupContent = `
            <b>${idx + 1}. ${h.name}</b><br>
            ${h.distance_km} KM away<br>
            <a href="${mapsUrl}" target="_blank" style="color:#2563eb; font-weight:600; text-decoration:none;">Get Directions →</a>
        `;
        let m = L.marker([h.lat, h.lng])
            .addTo(map)
            .bindPopup(popupContent);
        
        hospitalMarkers.push(m);
        bounds.extend([h.lat, h.lng]);
    });

    map.fitBounds(bounds, { padding: [40, 40], maxZoom: 15 });
}

function renderUIResults(data) {
    document.getElementById('analysis-card').style.display = 'block';
    document.getElementById('facilities-card').style.display = 'block';

    const triage = data.triage;
    const alertBanner = document.getElementById('alert-banner');
    if (triage.is_emergency) {
        alertBanner.style.display = 'flex';
        alertBanner.innerHTML = '🚨 Emergency Alert: High urgency detected! Call emergency transport immediately.';
    } else {
        alertBanner.style.display = 'none';
    }

    const termsDiv = document.getElementById('terms-badges');
    termsDiv.innerHTML = '';
    (data.nih_matched_terms || []).forEach(term => {
        const badge = document.createElement('span');
        badge.className = 'badge';
        badge.innerText = term;
        termsDiv.appendChild(badge);
    });

    document.getElementById('res-dept').innerText = triage.major_department;
    document.getElementById('res-spec').innerText = triage.specialist;
    document.getElementById('res-summary').innerText = triage.triage_summary;
    document.getElementById('res-firstaid').innerText = triage.first_aid_recommendation;

    document.getElementById('facilities-count').innerText = `${data.total_facilities_found} Facilities Found`;

    const listDiv = document.getElementById('hospital-list');
    listDiv.innerHTML = '';
    data.hospitals.forEach((h, idx) => {
        const item = document.createElement('div');
        item.className = 'hospital-item';
        let mapsUrl = `https://www.google.com/maps/dir/?api=1&destination=${h.lat},${h.lng}`;
        
        item.innerHTML = `
            <div class="hospital-info">
                <h4>${idx + 1}. ${h.name}</h4>
                <p>${h.formatted_address}</p>
                <span>${h.distance_km} KM away</span>
            </div>
            <a class="directions-link" href="${mapsUrl}" target="_blank">Directions</a>
        `;
        listDiv.appendChild(item);
    });
}

document.addEventListener('DOMContentLoaded', () => {
    initMap();

    document.getElementById('analyze-btn').addEventListener('click', async () => {
        const symptoms = document.getElementById('symptoms').value;
        const radius = document.querySelector('input[name="radius"]:checked').value;

        try {
            const res = await fetch('/api/analyze', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    symptoms: symptoms,
                    lat: userLat,
                    lng: userLng,
                    radius: parseFloat(radius)
                })
            });

            const data = await res.json();
            if (res.ok) {
                renderUIResults(data);
                displayHospitalsOnMap(data.hospitals);
            }
        } catch (e) {
            console.error('API Request Error:', e);
        }
    });
});