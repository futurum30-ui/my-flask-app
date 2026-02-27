# tasks.py
import sqlite3

def update_weekly(db_path='data/dashboard.db'):
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("""
    WITH weekly AS (
      SELECT
        region        AS region_name,
        date('now','-6 days')  AS week_start,
        date('now')            AS week_end,
        SUM(count)   AS applicant_count
      FROM Region_civil_date
      WHERE date BETWEEN date('now','-6 days') AND date('now')
      GROUP BY region
    )
    INSERT OR REPLACE INTO Region_civil_week_long
      (region_name, week_start, week_end, applicant_count)
    SELECT region_name, week_start, week_end, applicant_count
      FROM weekly;
    """)
    conn.commit()
    conn.close()
