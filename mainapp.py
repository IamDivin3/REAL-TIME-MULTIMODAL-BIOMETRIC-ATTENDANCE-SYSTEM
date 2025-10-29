import os, time, cv2, numpy as np
import db
from face_module import get_face_app
from iris_module import iris_code_from_frame


FACE_OK = 0.35
IRIS_OK = 0.60

W, H = 960, 600
FACE_DIM = 512  

def cosine(a: np.ndarray, b: np.ndarray) -> float:
    a = a.astype(np.float32); b = b.astype(np.float32)
    na = np.linalg.norm(a); nb = np.linalg.norm(b)
    if na == 0 or nb == 0: return 0.0
    return float(np.dot(a, b) / (na * nb))

def load_gallery():
    """Load only users whose face vectors match expected dimension"""
    users = db.get_users()
    gallery = []
    bad = []
    for uid, matric, name, fvec, ivec in users:
        if fvec is None or fvec.size != FACE_DIM:
            bad.append((matric, name, 0 if fvec is None else fvec.size))
            continue
        gallery.append({"id": uid, "matric": matric, "name": name, "f": fvec, "i": ivec})
    if bad:
        
        print("[WARN] Skipping users with invalid face vector length (re-enrol required):")
        for m, n, k in bad:
            print(f"       - {m} | {n} | length={k}, expected={FACE_DIM}")
    return gallery

def draw_banner(frame, text, color=(60, 180, 75)):
    overlay = frame.copy()
    cv2.rectangle(overlay, (0, 0), (frame.shape[1], 90), color, -1)
    cv2.addWeighted(overlay, 0.85, frame, 0.15, 0, frame)
    cv2.putText(frame, text, (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (255,255,255), 3, cv2.LINE_AA)

def main():
    db.init_db()
    gallery = load_gallery()
    app = get_face_app()

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("ERROR: cannot open camera"); return
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, H)

    use_iris = os.getenv("ENABLE_IRIS", "0") == "1"
    session  = os.getenv("SESSION_LABEL", "")

    last_accept_time = 0
    banner_text = ""
    while True:
        ok, frame = cap.read()
        if not ok: break
        frame = cv2.resize(frame, (W, H))

        faces = app.get(frame)
        for f in faces:
            x1, y1, x2, y2 = map(int, f.bbox)
            cv2.rectangle(frame, (x1,y1), (x2,y2), (0,255,0), 2)

            fv = f.normed_embedding.astype(np.float32)
            if fv.size != FACE_DIM:
                cv2.putText(frame, f"Bad live embedding dim {fv.size} (expected {FACE_DIM})",
                            (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0,0,255), 2)
                continue

            best_name, best_uid, best_score = None, None, 0.0

            for g in gallery:
                sc = cosine(fv, g["f"])
                if sc > best_score:
                    best_score = sc; best_name = g["name"]; best_uid = g["id"]

            si = 0.0; sf = best_score; sfused = sf
            ok_face = sf >= FACE_OK
            ok_iris = True
            if use_iris:
                iv = iris_code_from_frame(frame)
                gi = None
                if iv is not None and best_uid is not None:
                    for gg in gallery:
                        if gg["id"] == best_uid:
                            gi = gg.get("i"); break
                    if gi is not None:
                        na = np.linalg.norm(iv); nb = np.linalg.norm(gi)
                        si = float(np.dot(iv, gi) / (na*nb)) if (na and nb) else 0.0
                        ok_iris = si >= IRIS_OK
                        sfused = 0.5*sf + 0.5*si

            accepted = (best_uid is not None) and ok_face and ok_iris
            color = (0,255,0) if accepted else (0,0,255)
            cv2.putText(frame, f"face:{sf:.2f} iris:{si:.2f} fused:{sfused:.2f}",
                        (x1, max(20,y1-10)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

            if accepted and (time.time() - last_accept_time) > 2.0:
                db.log_attendance_unique(best_uid, sf, si, sfused, 1, session)
                banner_text = f"Student accepted: {best_name}"
                last_accept_time = time.time()

        if banner_text and (time.time() - last_accept_time) < 1.8:
            draw_banner(frame, banner_text)
        else:
            banner_text = ""

        cv2.imshow("Attendance (press Q to quit)", frame)
        if cv2.waitKey(1) & 0xFF in (ord('q'), 27):
            break

    cap.release(); cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
