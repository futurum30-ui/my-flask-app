# src/gps_tracker.py
from flask import Blueprint, request, jsonify
import sqlite3, os
from datetime import datetime

gps_bp = Blueprint('gps', __name__, url_prefix='/api/gps')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH  = os.path.join(BASE_DIR, '..', 'data', 'dashboard.db')

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

@gps_bp.route('/track', methods=['POST'])
def track():
    data    = request.get_json() or {}
    user_id = data.get('user_id')
    lat     = data.get('latitude')
    lon     = data.get('longitude')
    ts      = data.get('timestamp') or datetime.utcnow().isoformat()

    if not (user_id and lat and lon):
        return jsonify({'error':'missing field'}), 400

    conn = get_db(); c = conn.cursor()
    c.execute("""
      INSERT INTO gps_tracks (user_id, latitude, longitude, timestamp)
      VALUES (?, ?, ?, ?)
    """, (user_id, lat, lon, ts))
    conn.commit(); conn.close()
    return jsonify({'status':'ok'}), 200

@gps_bp.route('/latest-tracks', methods=['GET'])
def latest_tracks():
    user_id = request.args.get('user_id')
    if not user_id:
        return jsonify({'error':'missing user_id'}), 400

    conn = get_db(); c = conn.cursor()
    c.execute("""
      SELECT latitude, longitude
        FROM gps_tracks
       WHERE user_id = ?
       ORDER BY timestamp
    """, (user_id,))
    rows = c.fetchall(); conn.close()
    return jsonify([dict(r) for r in rows]), 200
