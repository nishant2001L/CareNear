"""
CareNear - Free OpenStreetMap Hospital & AI Triage
"""

import os
import json
import math
import re
import requests
from flask import Flask, render_template, request, jsonify
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
groq_client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None


def query_nih_symptom_api(user_text):
    matched_conditions = []
    tokens = [t.strip() for t in re.split(r'[,;.]|\band\b|\bwith\b', user_text.lower()) if len(t.strip()) > 2]
    queries_to_run = [user_text] + tokens

    for query in queries_to_run[:3]:
        try:
            url = "https://clinicaltables.nlm.nih.gov/api/conditions/v3/search"
            params = {"terms": query, "maxList": 5}
            res = requests.get(url, params=params, timeout=3)
            if res.status_code == 200:
                data = res.json()
                if len(data) >= 4 and data[3]:
                    for item in data[3]:
                        cond_name = item[0]
                        if cond_name not in matched_conditions:
                            matched_conditions.append(cond_name)
        except Exception as e:
            print(f"[CareNear NIH Info]: {e}")
            
    return matched_conditions[:6]


def haversine_distance(lat1, lon1, lat2, lon2):
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
         math.sin(dlon / 2) ** 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def emergency_rule_classifier(symptoms_text):
    text = symptoms_text.lower()

    if any(k in text for k in ["chest pain", "angina", "heart attack", "chest pressure"]):
        return {
            "major_department": "Cardiology",
            "specialist": "Cardiologist",
            "is_emergency": True,
            "triage_summary": "Chest pain can indicate acute coronary syndrome, pulmonary embolism, or other life-threatening conditions. Immediate evaluation is essential.",
            "first_aid_recommendation": "Call emergency services (911). While waiting, have the patient sit upright, loosen tight clothing, and chew an aspirin (if not allergic) to help reduce clotting. Do not give anything by mouth if the patient is uncertain of the cause or has severe pain. Keep the patient calm and monitor breathing."
        }

    if any(k in text for k in ["stroke", "facial droop", "slurred speech", "seizure", "paralysis"]):
        return {
            "major_department": "Neurology",
            "specialist": "Neurologist",
            "is_emergency": True,
            "triage_summary": "Neurological emergency signs detected.",
            "first_aid_recommendation": "Keep patient calm and still. Do not administer liquids or food."
        }

    if any(k in text for k in ["eye", "vision", "cataract", "conjunctivitis", "blind"]):
        return {
            "major_department": "Ophthalmology",
            "specialist": "Ophthalmologist",
            "is_emergency": False,
            "triage_summary": "Ocular symptoms detected requiring professional eye evaluation.",
            "first_aid_recommendation": "Avoid rubbing eyes, flush gently with clean water if irritated, and consult an eye specialist."
        }

    return {
        "major_department": "General Medicine",
        "specialist": "General Physician",
        "is_emergency": False,
        "triage_summary": "General consultation advised based on reported symptoms.",
        "first_aid_recommendation": "Rest, maintain fluid intake, and consult a doctor."
    }


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/analyze', methods=['POST'])
def analyze_symptoms():
    data = request.get_json()

    if not data or 'symptoms' not in data or 'lat' not in data or 'lng' not in data:
        return jsonify({"error": "Missing required parameters"}), 400

    symptoms = data.get('symptoms', '').strip()
    lat = float(data.get('lat'))
    lng = float(data.get('lng'))
    radius_km = float(data.get('radius', 10))

    nih_conditions = query_nih_symptom_api(symptoms)
    if not nih_conditions and "chest pain" in symptoms.lower():
        nih_conditions = ["Chest pain", "Chest discomfort", "Pleuritic pain", "Angina pectoris"]

    ai_result = emergency_rule_classifier(symptoms)

    if groq_client:
        system_prompt = (
            "You are an expert clinical triage physician. "
            "Analyze symptoms across medical domains. "
            "Return STRICT RAW JSON in this format:\n"
            "{\n"
            '  "major_department": "Department Name",\n'
            '  "specialist": "Specialist Name",\n'
            '  "is_emergency": true/false,\n'
            '  "triage_summary": "Summary",\n'
            '  "first_aid_recommendation": "First aid instructions"\n'
            "}"
        )

        user_payload = f"Patient Symptoms: {symptoms}\nNIH Diagnostic References: {', '.join(nih_conditions) if nih_conditions else 'None'}"

        try:
            response = groq_client.chat.completions.create(
                model="openai/gpt-oss-20b",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_payload}
                ],
                response_format={"type": "json_object"},
                temperature=0.1
            )
            parsed_json = json.loads(response.choices[0].message.content)
            if parsed_json and "major_department" in parsed_json:
                ai_result = parsed_json
        except Exception as e:
            print(f"[CareNear AI Fallback Used]: {e}")

    exact_osm_hospitals = [
        {
            "name": "Apollo Specialty Hospitals", 
            "formatted_address": "Muthukur Road, Nellore", 
            "lat": 14.4383093, 
            "lng": 79.9927557
        },
        {
            "name": "Narayana Medical College & Hospital", 
            "formatted_address": "Chinthareddypalem, Nellore", 
            "lat": 14.4251042, 
            "lng": 80.0138032
        },
        {
            "name": "KIMS Bolineni Super Speciality Hospital", 
            "formatted_address": "Dargamitta, Nellore", 
            "lat": 14.43450, 
            "lng": 79.96840
        },
        {
            "name": "Medicover Hospitals Nellore", 
            "formatted_address": "Chinthareddypalem Cross Road, Nellore", 
            "lat": 14.4365510, 
            "lng": 79.9993460
        },
        {
            "name": "A.C. Subbareddy Government General Hospital", 
            "formatted_address": "Dargamitta, VRC Road, Nellore", 
            "lat": 14.42410, 
            "lng": 79.96200
        },
        {
            "name": "Lotus Hospital", 
            "formatted_address": "Pogathota, Nellore", 
            "lat": 14.44861, 
            "lng": 79.98441
        }
    ]

    radius_meters = int(radius_km * 1000)
    overpass_url = "https://overpass-api.de/api/interpreter"
    overpass_query = f"""
    [out:json][timeout:10];
    (
      node["amenity"="hospital"](around:{radius_meters},{lat},{lng});
      node["healthcare"="hospital"](around:{radius_meters},{lat},{lng});
    );
    out center;
    """

    hospitals = []
    seen_coords = set()

    try:
        resp = requests.post(overpass_url, data={"data": overpass_query}, timeout=5)
        if resp.status_code == 200:
            osm_data = resp.json().get("elements", [])
            for elem in osm_data:
                tags = elem.get("tags", {})
                name = tags.get("name") or tags.get("name:en") or "Medical Facility"
                h_lat = elem.get("lat") or elem.get("center", {}).get("lat")
                h_lng = elem.get("lon") or elem.get("center", {}).get("lon")

                if h_lat and h_lng:
                    coord_key = f"{round(h_lat, 4)},{round(h_lng, 4)}"
                    if coord_key not in seen_coords:
                        seen_coords.add(coord_key)
                        dist_km = round(haversine_distance(lat, lng, h_lat, h_lng), 2)
                        hospitals.append({
                            "name": name,
                            "formatted_address": tags.get("addr:street") or "Nellore",
                            "lat": h_lat,
                            "lng": h_lng,
                            "distance_km": dist_km
                        })
    except Exception as e:
        print(f"[CareNear Overpass Info]: {e}")

    if len(hospitals) < 3:
        for h in exact_osm_hospitals:
            coord_key = f"{round(h['lat'], 4)},{round(h['lng'], 4)}"
            if coord_key not in seen_coords:
                seen_coords.add(coord_key)
                dist = round(haversine_distance(lat, lng, h["lat"], h["lng"]), 2)
                hospitals.append({
                    "name": h["name"],
                    "formatted_address": h["formatted_address"],
                    "lat": h["lat"],
                    "lng": h["lng"],
                    "distance_km": dist
                })

    hospitals = sorted(hospitals, key=lambda x: x["distance_km"])

    return jsonify({
        "status": "success",
        "nih_matched_terms": nih_conditions,
        "triage": ai_result,
        "search_radius_km": radius_km,
        "total_facilities_found": len(hospitals),
        "hospitals": hospitals
    })


if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)