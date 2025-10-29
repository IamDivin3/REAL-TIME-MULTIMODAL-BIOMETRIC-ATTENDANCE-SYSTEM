import cv2, time, numpy as np
from face_module import get_face_app
from iris_module import iris_code_from_frame
import db

db.init_db()
app = get_face_app()

cap = cv2.VideoCapture(0)
if not cap.isOpened(): raise SystemExit("Camera not found")

print("Look at the camera… capturing in 2s"); time.sleep(2)
ok, frame = cap.read()
if not ok: raise SystemExit("Failed to read frame")

faces = app.get(frame)
if not faces: raise SystemExit("No face found. Improve lighting and try again.")

faces.sort(key=lambda f: (f.bbox[2]-f.bbox[0])*(f.bbox[3]-f.bbox[1]), reverse=True)
fvec = faces[0].normed_embedding.astype(np.float32)

ivec = iris_code_from_frame(frame)
if ivec is None:
    print("Iris/periocular weak on RGB;")
    ivec = np.zeros(128, dtype=np.float32)

matric = input("Matric No: ").strip()
name = input("Full Name: ").strip()
uid = db.upsert_user(matric, name, fvec, ivec)
print("Enrolled:", uid, name)
cap.release()
