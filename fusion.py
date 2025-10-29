import numpy as np

# Weight values used for fusion 
W_FACE = 0.7      
W_IRIS = 0.3      

# Value Thresholds 
T_FACE  = 0.50
T_IRIS  = 0.50
T_FUSED = 0.55

def fuse_scores(s_face: float, s_iris: float,
                w_face: float = W_FACE, w_iris: float = W_IRIS) -> float:
    """Returns weighted sum of face & iris scores"""
    return w_face * float(s_face) + w_iris * float(s_iris)

def decision(s_face: float, s_iris: float):
    s_fused = fuse_scores(s_face, s_iris)
    accept = (s_face >= T_FACE) and (s_iris >= T_IRIS) and (s_fused >= T_FUSED)
    return accept, s_fused

