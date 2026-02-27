# tracker_dashboard.py
from datetime import datetime
import sqlite3
import json
import requests
from flask import Blueprint, request, jsonify, render_template_string, current_app

tracker_bp = Blueprint("tracker_dashboard", __name__)

# =========================
# DB 유틸
# =========================
def _db_path():
    # 메인 app.py에서 app.config["TRACKER_DB_PATH"] 설정 가능
    return current_app.config.get("TRACKER_DB_PATH", "instance/tracker.db")

def get_tracker_conn():
    conn = sqlite3.connect(_db_path())
    conn.row_factory = sqlite3.Row
    return conn

def init_tracker_db():
    conn = get_tracker_conn()
    cur = conn.cursor()

    # users (운전병 앱 로그인용)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tracker_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            bus_id   INTEGER NOT NULL,
            bus_no   TEXT NOT NULL
        )
    """)

    # locations
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tracker_locations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bus_id INTEGER NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            speed_kmh REAL,
            heading REAL,
            ts TEXT NOT NULL
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_tracker_locations_bus_ts ON tracker_locations(bus_id, ts)")

    # routes
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tracker_routes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tracker_route_points (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            route_id INTEGER NOT NULL,
            seq INTEGER NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_tracker_route_points_route_seq ON tracker_route_points(route_id, seq)")

    # bus_route 매핑
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tracker_bus_route (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bus_id INTEGER UNIQUE NOT NULL,
            route_id INTEGER NOT NULL
        )
    """)

    conn.commit()

    # 테스트 계정(없으면)
    cur.execute("SELECT 1 FROM tracker_users WHERE username=?", ("driver01",))
    if not cur.fetchone():
        cur.execute("INSERT INTO tracker_users(username,password,bus_id,bus_no) VALUES (?,?,?,?)", ("driver01","1234",3,"3번"))
        cur.execute("INSERT INTO tracker_users(username,password,bus_id,bus_no) VALUES (?,?,?,?)", ("driver02","1234",5,"5번"))
        conn.commit()

    conn.close()

@tracker_bp.before_app_request
def _ensure_tracker_db_once():
    # 요청마다 부르지만, 테이블 존재하면 빠르게 지나감
    # (원하면 앱 시작 시점에 init_tracker_db()를 직접 호출해도 됨)
    try:
        init_tracker_db()
    except Exception:
        pass

# =========================
# 간단 토큰 (테스트용)
# =========================
def make_token(username: str) -> str:
    return f"dummy-token-for-{username}"

def require_bearer():
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    return auth.split(" ", 1)[1]

# =========================
# API: 로그인/위치
# (prefix 아래로 붙음: /tracker/api/...)
# =========================
@tracker_bp.post("/api/login")
def api_login():
    data = request.get_json(force=True)
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    conn = get_tracker_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM tracker_users WHERE username=?", (username,))
    user = cur.fetchone()
    conn.close()

    if not user or user["password"] != password:
        return jsonify({"message": "아이디/비밀번호가 올바르지 않습니다."}), 401

    return jsonify({
        "token": make_token(username),
        "user": {"id": user["id"], "username": user["username"], "role": "driver"},
        "bus": {"id": user["bus_id"], "no": user["bus_no"]},
    })

@tracker_bp.post("/api/location")
def api_location():
    token = require_bearer()
    if not token:
        return jsonify({"message": "missing bearer token"}), 401

    data = request.get_json(force=True)
    bus_id = data.get("bus_id")
    lat = data.get("lat")
    lng = data.get("lng")
    speed_kmh = data.get("speed_kmh")
    heading = data.get("heading")

    if bus_id is None or lat is None or lng is None:
        return jsonify({"message": "invalid payload"}), 400

    conn = get_tracker_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO tracker_locations(bus_id,lat,lng,speed_kmh,heading,ts)
        VALUES (?,?,?,?,?,?)
    """, (
        int(bus_id),
        float(lat),
        float(lng),
        float(speed_kmh) if speed_kmh is not None else None,
        float(heading) if heading is not None else None,
        datetime.utcnow().isoformat()
    ))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok"})

@tracker_bp.get("/api/buses")
def api_buses():
    conn = get_tracker_conn()
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT bus_id FROM tracker_locations")
    buses = sorted([str(r["bus_id"]) for r in cur.fetchall()], key=lambda x: int(x))
    conn.close()
    return jsonify(buses)

@tracker_bp.get("/api/locations/latest")
def api_locations_latest():
    """
    각 bus_id 별 최신 1개 위치
    """
    conn = get_tracker_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT l.*
        FROM tracker_locations l
        JOIN (
            SELECT bus_id, MAX(ts) AS max_ts
            FROM tracker_locations
            GROUP BY bus_id
        ) m
        ON l.bus_id = m.bus_id AND l.ts = m.max_ts
    """)
    rows = cur.fetchall()
    conn.close()

    out = []
    for r in rows:
        out.append({
            "bus_id": r["bus_id"],
            "lat": r["lat"],
            "lng": r["lng"],
            "speed_kmh": r["speed_kmh"],
            "heading": r["heading"],
            "ts": r["ts"],
        })
    return jsonify(out)

@tracker_bp.get("/api/locations/latest/<bus_id>")
def api_location_latest_one(bus_id):
    conn = get_tracker_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM tracker_locations
        WHERE bus_id=?
        ORDER BY ts DESC
        LIMIT 1
    """, (int(bus_id),))
    r = cur.fetchone()
    conn.close()

    if not r:
        return jsonify({"message": "no location"}), 404

    return jsonify({
        "bus_id": r["bus_id"],
        "lat": r["lat"],
        "lng": r["lng"],
        "speed_kmh": r["speed_kmh"],
        "heading": r["heading"],
        "ts": r["ts"],
    })

# =========================
# 노선 CRUD + 버스-노선 매핑
# =========================
@tracker_bp.post("/api/routes")
def api_create_route():
    data = request.get_json(force=True)
    name = (data.get("name") or "").strip()
    points = data.get("points") or []  # [{"lat":..,"lng":..},...]

    if not name or not points:
        return jsonify({"message": "name/points required"}), 400

    conn = get_tracker_conn()
    cur = conn.cursor()
    cur.execute("INSERT INTO tracker_routes(name) VALUES (?)", (name,))
    route_id = cur.lastrowid

    for i, p in enumerate(points):
        cur.execute("""
            INSERT INTO tracker_route_points(route_id, seq, lat, lng)
            VALUES (?,?,?,?)
        """, (route_id, i, float(p["lat"]), float(p["lng"])))

    conn.commit()
    conn.close()
    return jsonify({"route_id": route_id})

@tracker_bp.get("/api/routes")
def api_routes():
    conn = get_tracker_conn()
    cur = conn.cursor()
    cur.execute("SELECT id, name FROM tracker_routes ORDER BY id DESC")
    out = [{"id": r["id"], "name": r["name"]} for r in cur.fetchall()]
    conn.close()
    return jsonify(out)

@tracker_bp.get("/api/routes/<route_id>")
def api_route_points(route_id):
    conn = get_tracker_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT lat, lng, seq
        FROM tracker_route_points
        WHERE route_id=?
        ORDER BY seq ASC
    """, (int(route_id),))
    out = [{"lat": r["lat"], "lng": r["lng"], "seq": r["seq"]} for r in cur.fetchall()]
    conn.close()
    return jsonify(out)

@tracker_bp.post("/api/bus_route")
def api_set_bus_route():
    data = request.get_json(force=True)
    bus_id = int(data["bus_id"])
    route_id = int(data["route_id"])

    conn = get_tracker_conn()
    cur = conn.cursor()

    cur.execute("SELECT id FROM tracker_bus_route WHERE bus_id=?", (bus_id,))
    row = cur.fetchone()
    if row:
        cur.execute("UPDATE tracker_bus_route SET route_id=? WHERE bus_id=?", (route_id, bus_id))
    else:
        cur.execute("INSERT INTO tracker_bus_route(bus_id, route_id) VALUES (?,?)", (bus_id, route_id))

    conn.commit()
    conn.close()
    return jsonify({"status": "ok"})

@tracker_bp.get("/api/bus_route/<bus_id>")
def api_get_bus_route(bus_id):
    conn = get_tracker_conn()
    cur = conn.cursor()
    cur.execute("SELECT route_id FROM tracker_bus_route WHERE bus_id=?", (int(bus_id),))
    row = cur.fetchone()
    conn.close()
    return jsonify({"bus_id": int(bus_id), "route_id": row["route_id"] if row else None})

# =========================
# 도로 따라 노선 (OSRM)
# =========================
OSRM_BASE = "https://router.project-osrm.org"  # 테스트용

def _downsample_coords(coords, max_points=90):
    if len(coords) <= max_points:
        return coords
    step = max(1, len(coords) // max_points)
    sampled = coords[::step]
    if sampled[-1] != coords[-1]:
        sampled.append(coords[-1])
    return sampled

@tracker_bp.get("/api/routes/<route_id>/road-geojson")
def api_route_road_geojson(route_id):
    conn = get_tracker_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT lat, lng, seq
        FROM tracker_route_points
        WHERE route_id=?
        ORDER BY seq ASC
    """, (int(route_id),))
    pts = cur.fetchall()
    conn.close()

    if not pts:
        return jsonify({"message": "no points"}), 404

    coords = [(p["lng"], p["lat"]) for p in pts]  # (lng,lat)
    coords = _downsample_coords(coords, max_points=90)

    coord_str = ";".join([f"{lng},{lat}" for (lng, lat) in coords])
    url = f"{OSRM_BASE}/route/v1/driving/{coord_str}"
    params = {"overview": "full", "geometries": "geojson", "steps": "false"}

    r = requests.get(url, params=params, timeout=10)
    if not r.ok:
        return jsonify({"message": "osrm error", "status": r.status_code, "text": r.text[:200]}), 502

    data = r.json()
    geom = data["routes"][0]["geometry"]  # GeoJSON LineString
    return jsonify({"type": "Feature", "properties": {"route_id": int(route_id)}, "geometry": geom})

# =========================
# Dashboard 페이지
# =========================
DASHBOARD_HTML = """<!doctype html><html><head>
<meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Tracker Dashboard</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<style>
body{margin:0;font-family:Arial;}
#top{padding:10px;border-bottom:1px solid #ddd;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
#map{height:calc(100vh - 60px)}
.pill{padding:6px 10px;border:1px solid #ddd;border-radius:999px;font-size:12px}
</style></head><body>
<div id="top">
<strong>버스 트래커 관제</strong>
<span class="pill" id="status">loading...</span>

<button onclick="toggleMode()"><span id="btnText">전체 보기</span></button>

<select id="busSelect"></select>
<button onclick="focusSelectedBus()">선택 버스 이동</button>

<select id="routeSelect"></select>
<button onclick="assignRoute()">선택 버스에 노선 지정</button>
</div>

<div id="map"></div>

<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const API_BASE = "{{ api_base }}"; // 예: "/tracker"
const statusEl=document.getElementById('status');
const busSelect=document.getElementById('busSelect');
const routeSelect=document.getElementById('routeSelect');
const btnText=document.getElementById('btnText');

const map=L.map('map').setView([37.5665,126.9780],12);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19}).addTo(map);

const COLORS=['#e6194B','#3cb44b','#4363d8','#f58231','#911eb4','#46f0f0','#f032e6','#bcf60c','#fabebe','#008080'];
const busLayers=new Map(); // bus_id -> {marker, polyline, color}
let allMode=true;

let routeLayer=null;

async function fetchJson(url, opts){
  const res=await fetch(url, opts);
  if(!res.ok) throw new Error('HTTP '+res.status);
  return await res.json();
}

function colorForBus(busId){
  const n=parseInt(busId,10);
  return COLORS[(isNaN(n)?0:n)%COLORS.length];
}

function showOnlySelected(){
  const selected=busSelect.value;
  for(const [busId, layer] of busLayers.entries()){
    const show=(busId===selected);
    if(show){
      if(!map.hasLayer(layer.marker)) layer.marker.addTo(map);
      if(!map.hasLayer(layer.polyline)) layer.polyline.addTo(map);
    }else{
      if(map.hasLayer(layer.marker)) map.removeLayer(layer.marker);
      if(map.hasLayer(layer.polyline)) map.removeLayer(layer.polyline);
    }
  }
}

function showAll(){
  for(const [_, layer] of busLayers.entries()){
    if(!map.hasLayer(layer.marker)) layer.marker.addTo(map);
    if(!map.hasLayer(layer.polyline)) layer.polyline.addTo(map);
  }
}

function fitAllBuses(){
  const latlngs=[];
  for(const [_, layer] of busLayers.entries()){
    latlngs.push(layer.marker.getLatLng());
  }
  if(latlngs.length>=2){
    map.fitBounds(L.latLngBounds(latlngs), {padding:[30,30]});
  }
}

function toggleMode(){
  allMode=!allMode;
  btnText.textContent = allMode ? '전체 보기' : '선택 보기';

  if(!allMode){
    if(!busSelect.value){
      alert('버스를 먼저 선택하세요');
      allMode=true;
      btnText.textContent='전체 보기';
      return;
    }
    showOnlySelected();
    focusSelectedBus();
  }else{
    showAll();
    fitAllBuses();
  }
}

async function focusSelectedBus(){
  const busId=busSelect.value;
  if(!busId) return alert('버스를 선택하세요');

  const layer=busLayers.get(busId);
  if(layer){
    const ll=layer.marker.getLatLng();
    map.flyTo(ll, 17, {animate:true, duration:0.8});
    layer.marker.openTooltip();
    if(!allMode) showOnlySelected();
    await drawRouteForBus(busId);
    return;
  }

  try{
    const one=await fetchJson(`${API_BASE}/api/locations/latest/${busId}`);
    map.flyTo([one.lat, one.lng], 17, {animate:true, duration:0.8});
    await drawRouteForBus(busId);
  }catch(e){
    alert('해당 버스 위치 데이터가 아직 없습니다.');
  }
}

async function loadBuses(){
  const buses=await fetchJson(`${API_BASE}/api/buses`);
  busSelect.innerHTML='';
  const optAll=document.createElement('option');
  optAll.value='';
  optAll.textContent='(버스 선택)';
  busSelect.appendChild(optAll);
  for(const b of buses){
    const opt=document.createElement('option');
    opt.value=b;
    opt.textContent='BUS '+b;
    busSelect.appendChild(opt);
  }
}

async function loadRoutes(){
  const routes=await fetchJson(`${API_BASE}/api/routes`);
  routeSelect.innerHTML='';
  const opt=document.createElement('option');
  opt.value='';
  opt.textContent='(노선 선택)';
  routeSelect.appendChild(opt);
  for(const r of routes){
    const o=document.createElement('option');
    o.value=r.id;
    o.textContent=`${r.id}: ${r.name}`;
    routeSelect.appendChild(o);
  }
}

function upsertBusLayer(item){
  const busId=String(item.bus_id);
  const latlng=[item.lat, item.lng];
  const color=colorForBus(busId);

  let layer=busLayers.get(busId);
  if(!layer){
    const m=L.circleMarker(latlng,{radius:7,weight:2,color:color}).addTo(map);
    m.bindTooltip(`BUS ${busId}`);
    const line=L.polyline([latlng],{weight:3,color:color}).addTo(map);
    layer={marker:m, polyline:line, color:color};
    busLayers.set(busId, layer);
  }else{
    layer.marker.setLatLng(latlng);
    const pts=layer.polyline.getLatLngs();
    pts.push(latlng);
    if(pts.length>500) pts.splice(0, pts.length-500);
    layer.polyline.setLatLngs(pts);
  }
}

async function refreshAll(){
  const latest=await fetchJson(`${API_BASE}/api/locations/latest`);
  statusEl.textContent=`buses=${latest.length} (2s refresh)`;

  for(const item of latest){
    upsertBusLayer(item);
  }

  if(!allMode) showOnlySelected();
}

async function drawRouteForBus(busId){
  const br=await fetchJson(`${API_BASE}/api/bus_route/${busId}`);

  if(routeLayer){ map.removeLayer(routeLayer); routeLayer=null; }
  if(!br.route_id) return;

  const feature=await fetchJson(`${API_BASE}/api/routes/${br.route_id}/road-geojson`);
  routeLayer=L.geoJSON(feature, {style:{weight:5, opacity:0.75}}).addTo(map);
  map.fitBounds(routeLayer.getBounds(), {padding:[20,20]});
}

async function assignRoute(){
  const busId=busSelect.value;
  const routeId=routeSelect.value;
  if(!busId || !routeId) return alert('버스/노선을 선택하세요');

  await fetchJson(`${API_BASE}/api/bus_route`, {
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({bus_id: parseInt(busId,10), route_id: parseInt(routeId,10)})
  });

  await drawRouteForBus(busId);
  alert('노선 지정 완료');
}

busSelect.addEventListener('change', async ()=>{
  if(!busSelect.value) return;
  allMode=false;
  btnText.textContent='선택 보기';
  showOnlySelected();
  await focusSelectedBus();
});

(async ()=>{
  await loadBuses();
  await loadRoutes();
  setInterval(refreshAll, 2000);
})();
</script></body></html>"""

@tracker_bp.get("/dashboard")
def tracker_dashboard_page():
    # url_prefix="/tracker"로 붙이면 api_base는 "/tracker"
    # url_prefix를 바꾸면 여기만 수정하면 됨
    return render_template_string(DASHBOARD_HTML, api_base=request.script_root + request.path.rsplit("/",1)[0])
