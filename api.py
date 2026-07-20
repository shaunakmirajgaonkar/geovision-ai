"""
GeoVision AI — FastAPI service for region analysis and change detection.
Run with: uvicorn api:app --reload --port 8002
"""

from datetime import datetime, timedelta
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
import psycopg2
import psycopg2.extras

from geo_intelligence import DB_CONFIG

app = FastAPI(title="GeoVision AI - Satellite Intelligence API", version="1.0")


def get_conn():
    return psycopg2.connect(**DB_CONFIG, cursor_factory=psycopg2.extras.RealDictCursor)


@app.get("/health")
def health():
    return {"status": "ok", "time": datetime.now().isoformat()}


@app.get("/regions/latest")
def regions_latest():
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM region_latest ORDER BY region_id")
        rows = cur.fetchall()
        cur.close()
        conn.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error: {e}")

    return {"regions": rows}


@app.get("/region/{region_id}/history")
def region_history(region_id: str, since_days: int = Query(365, ge=1, le=3650)):
    since = datetime.now() - timedelta(days=since_days)
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT mean_ndvi, mean_ndwi, mean_ndbi, vegetation_health,
                   land_cover_pct, timestamp
            FROM region_analysis
            WHERE region_id = %s AND timestamp >= %s
            ORDER BY timestamp
            """,
            (region_id, since),
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error: {e}")

    return {"region_id": region_id, "data": rows}


@app.get("/region/{region_id}/changes")
def region_changes(region_id: str, since_days: int = Query(365, ge=1, le=3650)):
    since = datetime.now() - timedelta(days=since_days)
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT before_date, after_date, pct_changed, pct_increased,
                   pct_decreased, dominant_event, timestamp
            FROM change_events
            WHERE region_id = %s AND timestamp >= %s
            ORDER BY after_date DESC
            """,
            (region_id, since),
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error: {e}")

    return {"region_id": region_id, "changes": rows}


@app.get("/changes/recent")
def recent_changes(limit: int = Query(20, ge=1, le=200)):
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM change_events ORDER BY timestamp DESC LIMIT %s",
            (limit,),
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error: {e}")

    return {"changes": rows}
