import sqlite3, pandas as pd
import os

# Used to create a dedicated folder for exports
EXPORT_DIR = os.path.join(os.path.dirname(__file__), "AttendanceLogs")
os.makedirs(EXPORT_DIR, exist_ok=True)

# File path indicating timestamp 
filename = f"attendance_log_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.csv"
filepath = os.path.join(EXPORT_DIR, filename)

# Export query
con = sqlite3.connect("attendance.db")
df = pd.read_sql("""
SELECT a.id, a.timestamp, a.session, a.lane, a.s_face, a.s_iris, a.s_fused, a.accepted,
       u.matric_no, u.full_name
FROM attendance a
LEFT JOIN users u ON u.id = a.user_id
ORDER BY a.timestamp DESC
""", con)
df.to_csv(filepath, index=False)

print(f"✅ Exported to {filepath}")
