import os, sqlite3, json, numpy as np
from datetime import datetime
from typing import List, Tuple, Optional
from pathlib import Path


try:
    from cryptography.fernet import Fernet
    _FERNET = None
    _KEY_PATH = Path(__file__).with_name("secret.key")
    if _KEY_PATH.exists():
        _FERNET = Fernet(_KEY_PATH.read_bytes())
except Exception:
    _FERNET = None

DB_PATH = str(Path(__file__).with_name("attendance.db"))

def _get_conn():
    return sqlite3.connect(DB_PATH)

def _table_columns(cur, table: str) -> set:
    cur.execute(f"PRAGMA table_info({table});")
    return {row[1] for row in cur.fetchall()}

def init_db():
    con = _get_conn(); cur = con.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        matric_no TEXT UNIQUE NOT NULL,
        full_name TEXT NOT NULL,
        face_vec BLOB NOT NULL,
        iris_vec BLOB
    );""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS attendance(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        timestamp TEXT NOT NULL,
        lane TEXT NOT NULL DEFAULT 'single',
        s_face REAL NOT NULL,
        s_iris REAL NOT NULL,
        s_fused REAL NOT NULL,
        accepted INTEGER NOT NULL,
        session TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS lecturers(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'admin',
        password_hash BLOB NOT NULL,
        created_at TEXT NOT NULL,
        last_login TEXT
    );""")

    ucols = _table_columns(cur, "users")
    if "iris_vec" not in ucols: cur.execute("ALTER TABLE users ADD COLUMN iris_vec BLOB;")
    if "face_vec" not in ucols: cur.execute("ALTER TABLE users ADD COLUMN face_vec BLOB;")
    if "full_name" not in ucols: cur.execute("ALTER TABLE users ADD COLUMN full_name TEXT NOT NULL DEFAULT 'Unknown';")

    lcols = _table_columns(cur, "lecturers")
    if "role" not in lcols: cur.execute("ALTER TABLE lecturers ADD COLUMN role TEXT NOT NULL DEFAULT 'admin';")
    if "created_at" not in lcols: cur.execute("ALTER TABLE lecturers ADD COLUMN created_at TEXT NOT NULL DEFAULT '' ;")
    if "last_login" not in lcols: cur.execute("ALTER TABLE lecturers ADD COLUMN last_login TEXT;")

    con.commit(); con.close()
    
    
def _enc_array(arr: Optional[np.ndarray]) -> Optional[bytes]:
    if arr is None: return None
    a = np.asarray(arr, dtype=np.float32)
    data = json.dumps(a.tolist()).encode("utf-8")
    return _FERNET.encrypt(data) if _FERNET else data

def _dec_array(blob: Optional[bytes]) -> np.ndarray:
    if not blob:
        return np.array([], dtype=np.float32)
    
    if _FERNET:
        try:
            raw = _FERNET.decrypt(blob)
            return np.array(json.loads(raw.decode("utf-8")), dtype=np.float32)
        except Exception:
            pass
   
    try:
        return np.array(json.loads(blob.decode("utf-8")), dtype=np.float32)
    except Exception:
        pass
   
    try:
        return np.frombuffer(blob, dtype=np.float32)
    except Exception:
        pass
    
    return np.array([], dtype=np.float32)

# Users
def upsert_user(matric: str, name: str, face_vec: np.ndarray, iris_vec: Optional[np.ndarray]) -> int:
    init_db()
    con = _get_conn(); cur = con.cursor()
    face_blob = _enc_array(face_vec)
    iris_blob = _enc_array(iris_vec) if (iris_vec is not None and np.asarray(iris_vec).size) else None
    cur.execute("SELECT id FROM users WHERE matric_no=?;", (matric,))
    row = cur.fetchone()
    if row:
        cur.execute("UPDATE users SET full_name=?, face_vec=?, iris_vec=? WHERE id=?;",
                    (name, face_blob, iris_blob, row[0])); uid = row[0]
    else:
        cur.execute("INSERT INTO users(matric_no, full_name, face_vec, iris_vec) VALUES(?,?,?,?);",
                    (matric, name, face_blob, iris_blob)); uid = cur.lastrowid
    con.commit(); con.close()
    return uid

def get_users() -> List[Tuple[int, str, str, np.ndarray, Optional[np.ndarray]]]:
    init_db()
    con = _get_conn(); cur = con.cursor()
    cur.execute("SELECT id, matric_no, full_name, face_vec, iris_vec FROM users;")
    out = []
    for uid, m, n, fblob, iblob in cur.fetchall():
        fvec = _dec_array(fblob)
        ivec = _dec_array(iblob) if iblob else None
        out.append((uid, m, n, fvec, ivec))
    con.close()
    return out

def delete_user(matric: str) -> bool:
    con = _get_conn(); cur = con.cursor()
    cur.execute("SELECT id FROM users WHERE matric_no=?;", (matric,))
    row = cur.fetchone()
    if not row: con.close(); return False
    uid = row[0]
    cur.execute("DELETE FROM attendance WHERE user_id=?;", (uid,))
    cur.execute("DELETE FROM users WHERE id=?;", (uid,))
    con.commit(); con.close(); return True

def normalize_user_vectors() -> int:
    init_db()
    con = _get_conn(); cur = con.cursor()
    cur.execute("SELECT id, face_vec, iris_vec FROM users;")
    rows = cur.fetchall(); count = 0
    for uid, fblob, iblob in rows:
        try:
            fvec = _dec_array(fblob)
            ivec = _dec_array(iblob) if iblob else None
            cur.execute("UPDATE users SET face_vec=?, iris_vec=? WHERE id=?;",
                        (_enc_array(fvec), _enc_array(ivec) if (ivec is not None and ivec.size) else None, uid))
            count += 1
        except Exception:
            pass
    con.commit(); con.close(); return count

# Attendance
def log_attendance_unique(user_id: int, s_face: float, s_iris: float, s_fused: float,
                          accepted: int, session: str = ""):
    con = _get_conn(); cur = con.cursor()
    today = datetime.now().strftime("%Y-%m-%d")
    cur.execute("""SELECT id FROM attendance
                   WHERE user_id=? AND substr(timestamp,1,10)=? AND ifnull(session,'')=?;""",
                (user_id, today, session or ""))
    if cur.fetchone():
        con.close(); return
    cur.execute("""INSERT INTO attendance(user_id, timestamp, s_face, s_iris, s_fused, accepted, session)
                   VALUES(?,?,?,?,?,?,?);""",
                (user_id, datetime.now().isoformat(timespec="seconds"), s_face, s_iris, s_fused, accepted, session))
    con.commit(); con.close()

# Lecturers
import bcrypt
def _hash_password(p: str) -> bytes: return bcrypt.hashpw(p.encode("utf-8"), bcrypt.gensalt())
def _check_password(p: str, ph: bytes) -> bool:
    try: return bcrypt.checkpw(p.encode("utf-8"), ph)
    except Exception: return False

def create_lecturer(email: str, full_name: str, password: str, role: str = "lecturer") -> int:
    init_db()
    con = _get_conn(); cur = con.cursor()
    cur.execute("SELECT 1 FROM lecturers WHERE email=?;", (email.strip().lower(),))
    if cur.fetchone(): con.close(); raise ValueError("Email already exists")
    ph = _hash_password(password); now = datetime.now().isoformat(timespec="seconds")
    cur.execute("""INSERT INTO lecturers(email, full_name, role, password_hash, created_at)
                   VALUES(?,?,?,?,?);""", (email.strip().lower(), full_name.strip(), role, ph, now))
    lid = cur.lastrowid; con.commit(); con.close(); return lid

def verify_lecturer(email: str, password: str):
    init_db()
    con = _get_conn(); cur = con.cursor()
    cur.execute("""SELECT id, email, full_name, role, password_hash FROM lecturers WHERE email=?;""",
                (email.strip().lower(),))
    row = cur.fetchone()
    if not row: con.close(); return None
    lid, e, name, role, ph = row
    if _check_password(password, ph):
        cur.execute("UPDATE lecturers SET last_login=? WHERE id=?;", (datetime.now().isoformat(timespec="seconds"), lid))
        con.commit(); con.close()
        return {"id": lid, "email": e, "full_name": name, "role": role}
    con.close(); return None

def count_lecturers() -> int:
    init_db(); con = _get_conn(); cur = con.cursor()
    cur.execute("SELECT COUNT(*) FROM lecturers;"); n = cur.fetchone()[0]; con.close(); return n

def list_lecturers() -> List[Tuple[int, str, str, str, str]]:
    con = _get_conn(); cur = con.cursor()
    cur.execute("SELECT id, email, full_name, role, created_at FROM lecturers ORDER BY created_at DESC;")
    rows = cur.fetchall(); con.close(); return rows

def delete_lecturer(email: str) -> bool:
    con = _get_conn(); cur = con.cursor()
    cur.execute("SELECT id, role FROM lecturers WHERE email=?;", (email.strip().lower(),))
    row = cur.fetchone()
    if not row: con.close(); return False
    lid, role = row
    if role == "admin":
        cur.execute("SELECT COUNT(*) FROM lecturers WHERE role='admin';"); n_admin = cur.fetchone()[0]
        if n_admin <= 1: con.close(); raise ValueError("Cannot delete the last admin account.")
    cur.execute("DELETE FROM lecturers WHERE id=?;", (lid,))
    con.commit(); con.close(); return True

def update_lecturer_password(email: str, new_password: str) -> None:
    con = _get_conn(); cur = con.cursor()
    ph = _hash_password(new_password)
    cur.execute("UPDATE lecturers SET password_hash=? WHERE email=?;", (ph, email.strip().lower()))
    if cur.rowcount == 0: con.commit(); con.close(); raise ValueError("Lecturer not found.")
    con.commit(); con.close()

def update_lecturer_role(email: str, new_role: str) -> None:
    assert new_role in ("admin", "lecturer")
    con = _get_conn(); cur = con.cursor()
    cur.execute("UPDATE lecturers SET role=? WHERE email=?;", (new_role, email.strip().lower()))
    if cur.rowcount == 0: con.commit(); con.close(); raise ValueError("Lecturer not found.")
    con.commit(); con.close()

def change_my_password(email: str, old_password: str, new_password: str) -> bool:
    con = _get_conn(); cur = con.cursor()
    cur.execute("SELECT password_hash FROM lecturers WHERE email=?;", (email.strip().lower(),))
    row = cur.fetchone()
    if not row: con.close(); raise ValueError("Lecturer not found.")
    if not _check_password(old_password, row[0]):
        con.close(); return False
    ph = _hash_password(new_password)
    cur.execute("UPDATE lecturers SET password_hash=? WHERE email=?;", (ph, email.strip().lower()))
    con.commit(); con.close()
    return True
