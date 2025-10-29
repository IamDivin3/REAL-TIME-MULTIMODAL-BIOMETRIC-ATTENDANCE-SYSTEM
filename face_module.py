# face_module.py
import numpy as np
from insightface.app import FaceAnalysis

_app = None

def get_face_app():
    """Used to Load InsightFace ArcFace once, with faster detector size"""
    global _app
    if _app is None:
        _app = FaceAnalysis(name='buffalo_l')
        _app.prepare(ctx_id=-1, det_size=(320, 320))  
    return _app

def cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity between two vectors"""
    denom = (np.linalg.norm(a) * np.linalg.norm(b) + 1e-6)
    return float(np.dot(a, b) / denom)
