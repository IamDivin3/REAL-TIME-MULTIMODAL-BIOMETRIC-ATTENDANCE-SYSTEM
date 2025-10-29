# debug_check.py
import db, numpy as np
db.init_db()
users = db.get_users()
print(f"Loaded users: {len(users)}")
for uid, matric, name, fvec, ivec in users:
    print(uid, matric, name, fvec.shape, float(np.linalg.norm(fvec)))
