import cv2, numpy as np, mediapipe as mp
from skimage.feature import local_binary_pattern

mp_face_mesh = mp.solutions.face_mesh

def iris_code_from_frame(frame: np.ndarray) -> np.ndarray | None:
    """Extract 128-D iris/periocular vector using MediaPipe + LBP"""
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    with mp_face_mesh.FaceMesh(
        static_image_mode=False,
        max_num_faces=1,
        refine_landmarks=True
    ) as fm:
        res = fm.process(rgb)
        if not res.multi_face_landmarks:
            return None
        h, w = frame.shape[:2]

        def crop(ids):
            xs, ys = [], []
            lms = res.multi_face_landmarks[0].landmark
            for idx in ids:
                lm = lms[idx]
                xs.append(int(lm.x * w)); ys.append(int(lm.y * h))
            x1, x2 = max(min(xs)-5, 0), min(max(xs)+5, w-1)
            y1, y2 = max(min(ys)-5, 0), min(max(ys)+5, h-1)
            return frame[y1:y2, x1:x2]

        right_ids = [469,470,471,472,474,475,476,477]
        left_ids  = [474,475,476,477,469,470,471,472]
        roi_r, roi_l = crop(right_ids), crop(left_ids)

        def hist(roi):
            if roi is None or roi.size == 0: return None
            g = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            g = cv2.resize(g, (64,64)); g = cv2.equalizeHist(g)
            lbp = local_binary_pattern(g, P=8, R=1, method='uniform')
            hst, _ = np.histogram(lbp.ravel(), bins=64, range=(0,64), density=True)
            return hst.astype(np.float32)

        hr, hl = hist(roi_r), hist(roi_l)
        if hr is None or hl is None: return None
        return np.concatenate([hr, hl]).astype(np.float32)

def chi_square_sim(p: np.ndarray, q: np.ndarray, eps=1e-7) -> float:
    d = 0.5 * np.sum(((p - q) ** 2) / (p + q + eps))
    return float(1.0 / (1.0 + d))
