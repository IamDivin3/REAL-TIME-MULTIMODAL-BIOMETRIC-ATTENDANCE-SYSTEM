import os, sys, subprocess, time
from pathlib import Path
from typing import Optional
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from tkinter import font as tkfont

import cv2
from PIL import Image, ImageTk
import numpy as np

import db
from face_module import get_face_app
from iris_module import iris_code_from_frame

ROOT = Path(__file__).resolve().parent
attendance_proc = None
current_user = None  
iris_var = None      
status_var = None
btn_start = None
btn_stop = None


def center_window(win: tk.Tk | tk.Toplevel, w=720, h=560, resizable=False):
    win.update_idletasks()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    x, y = (sw // 2) - (w // 2), (sh // 2) - (h // 2)
    win.geometry(f"{w}x{h}+{x}+{y}")
    if not resizable:
        win.resizable(False, False)

def set_style(root: tk.Tk | tk.Toplevel):
    style = ttk.Style(root)
    try: style.theme_use("clam")
    except tk.TclError: pass
    for name in ("TkDefaultFont","TkTextFont","TkMenuFont","TkHeadingFont","TkCaptionFont","TkFixedFont"):
        try:
            f = tkfont.nametofont(name); f.configure(family="Segoe UI", size=10)
        except Exception: pass
    style.configure("Hero.TLabel", font=("Segoe UI Semibold", 20))
    style.configure("Card.TFrame", background="#ffffff")
    style.configure("Accent.TButton", font=("Segoe UI Semibold", 10))
    style.configure("Danger.TButton", foreground="#fff", background="#d9534f")
    style.map("Danger.TButton", background=[("active","#c64541")])
    style.configure("Status.TLabel", foreground="#555", font=("Segoe UI", 9))

def toast(root: tk.Tk, msg: str, ms: int = 1800):
    tw = tk.Toplevel(root); tw.overrideredirect(True); tw.attributes("-topmost", True)
    tw.configure(bg="#333"); lbl = tk.Label(tw, text=msg, fg="#fff", bg="#333", font=("Segoe UI",10), padx=14, pady=10)
    lbl.pack()
    root.update_idletasks(); rx, ry = root.winfo_rootx(), root.winfo_rooty()
    rw, rh = root.winfo_width(), root.winfo_height()
    tw.update_idletasks(); w,h = tw.winfo_width(), tw.winfo_height()
    tw.geometry(f"{w}x{h}+{rx+rw-w-14}+{ry+rh-h-14}")
    tw.after(ms, tw.destroy)

# auth
class SignupWindow(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master); set_style(self)
        self.title("Create Admin Account"); center_window(self, 420, 300)
        frm = ttk.Frame(self, padding=16); frm.pack(fill="both", expand=True)
        ttk.Label(frm, text="Full Name").pack(anchor="w"); self.name = ttk.Entry(frm, width=36); self.name.pack(pady=(0,8))
        ttk.Label(frm, text="Email").pack(anchor="w"); self.email = ttk.Entry(frm, width=36); self.email.pack(pady=(0,8))
        ttk.Label(frm, text="Password").pack(anchor="w"); self.pw = ttk.Entry(frm, width=36, show="*"); self.pw.pack(pady=(0,14))
        ttk.Button(frm, text="Create Admin", style="Accent.TButton", command=self.create_admin).pack(fill="x")
        ttk.Button(frm, text="Cancel", command=self.destroy).pack(fill="x", pady=(8,0))
    def create_admin(self):
        name, email, pw = self.name.get().strip(), self.email.get().strip(), self.pw.get().strip()
        if not (name and email and pw): messagebox.showwarning("Missing","Fill all fields."); return
        try:
            db.create_lecturer(email, name, pw, role="admin")
            messagebox.showinfo("Success","Admin account created. Please sign in."); self.destroy()
        except Exception as e:
            messagebox.showerror("Error", str(e))

class LoginWindow(tk.Toplevel):
    def __init__(self, master, on_success):
        super().__init__(master); set_style(self)
        self.title("Sign In"); center_window(self, 420, 310)
        self.on_success = on_success
        self.grab_set(); self.focus_force()
        frm = ttk.Frame(self, padding=16); frm.pack(fill="both", expand=True)
        ttk.Label(frm, text="Email").pack(anchor="w"); self.email = ttk.Entry(frm, width=36); self.email.pack(pady=(0,8))
        ttk.Label(frm, text="Password").pack(anchor="w"); self.pw = ttk.Entry(frm, width=36, show="*"); self.pw.pack(pady=(0,12))
        b = ttk.Frame(frm); b.pack(fill="x")
        ttk.Button(b, text="Sign In", style="Accent.TButton", command=self.try_login).pack(side="left", expand=True, fill="x", padx=(0,6))
        ttk.Button(b, text="Exit", command=self.exit_app).pack(side="left", expand=True, fill="x", padx=(6,0))
        links = ttk.Frame(frm); links.pack(fill="x", pady=(10,0))
        if db.count_lecturers() == 0:
            ttk.Button(links, text="Create Admin Account", command=lambda: SignupWindow(self)).pack(fill="x")
        else:
            ttk.Label(links, text="Forgot password? Ask an admin to reset it.", foreground="#666").pack(fill="x")
        self.bind("<Return>", lambda e: self.try_login())
    def try_login(self):
        global current_user
        user = db.verify_lecturer(self.email.get().strip(), self.pw.get().strip())
        if user:
            current_user = user
            messagebox.showinfo("Welcome", f"Signed in as {user['full_name']}")
            self.on_success(); self.destroy()
        else:
            messagebox.showerror("Sign In Failed", "Invalid email or password.")
    def exit_app(self):
        self.destroy(); self.master.destroy()

# manage lecturers 
class ChangePasswordWindow(tk.Toplevel):
    def __init__(self, master, email: str):
        super().__init__(master); set_style(self)
        self.email = email
        self.title("Change My Password"); center_window(self, 420, 280)
        frm = ttk.Frame(self, padding=16); frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=f"Email: {email}", style="Status.TLabel").pack(anchor="w", pady=(0,6))
        ttk.Label(frm, text="Current password").pack(anchor="w"); self.old = ttk.Entry(frm, show="*", width=36); self.old.pack(pady=(0,8))
        ttk.Label(frm, text="New password").pack(anchor="w"); self.new1 = ttk.Entry(frm, show="*", width=36); self.new1.pack(pady=(0,8))
        ttk.Label(frm, text="Confirm new password").pack(anchor="w"); self.new2 = ttk.Entry(frm, show="*", width=36); self.new2.pack(pady=(0,12))
        btns = ttk.Frame(frm); btns.pack(fill="x")
        ttk.Button(btns, text="Update Password", style="Accent.TButton", command=self.do_change).pack(side="left", expand=True, fill="x", padx=(0,6))
        ttk.Button(btns, text="Close", command=self.destroy).pack(side="left", expand=True, fill="x", padx=(6,0))
    def do_change(self):
        o, n1, n2 = self.old.get(), self.new1.get(), self.new2.get()
        if not (o and n1 and n2): messagebox.showwarning("Missing","Fill all fields."); return
        if n1 != n2: messagebox.showerror("Mismatch","New passwords do not match."); return
        ok = db.change_my_password(self.email, o, n1)
        if ok: messagebox.showinfo("Success","Password updated."); self.destroy()
        else: messagebox.showerror("Error","Current password is incorrect.")

class ManageLecturersWindow(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master); set_style(self)
        self.title("Manage Lecturers"); center_window(self, 720, 520)
        wrap = ttk.Frame(self, style="Card.TFrame", padding=16); wrap.pack(fill="both", expand=True, padx=18, pady=18)

        form = ttk.LabelFrame(wrap, text="Add Lecturer"); form.pack(fill="x", pady=(0,10))
        ttk.Label(form, text="Full Name").grid(row=0, column=0, sticky="w", padx=6, pady=6)
        ttk.Label(form, text="Email").grid(row=0, column=2, sticky="w", padx=6, pady=6)
        ttk.Label(form, text="Password").grid(row=0, column=4, sticky="w", padx=6, pady=6)
        ttk.Label(form, text="Role").grid(row=0, column=6, sticky="w", padx=6, pady=6)

        self.fn = ttk.Entry(form, width=18); self.fn.grid(row=0, column=1, padx=6, pady=6)
        self.em = ttk.Entry(form, width=20); self.em.grid(row=0, column=3, padx=6, pady=6)
        self.pw = ttk.Entry(form, width=16, show="*"); self.pw.grid(row=0, column=5, padx=6, pady=6)
        self.role = ttk.Combobox(form, values=["lecturer","admin"], width=10, state="readonly"); self.role.set("lecturer"); self.role.grid(row=0, column=7, padx=6, pady=6)
        ttk.Button(form, text="Add", style="Accent.TButton", command=self.add_lecturer).grid(row=0, column=8, padx=8, pady=6)

        cols = ("email","name","role","created")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", height=14)
        for c, w in zip(cols, (210, 220, 100, 150)):
            self.tree.heading(c, text=c.capitalize()); self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True)

        btns = ttk.Frame(wrap); btns.pack(fill="x", pady=10)
        ttk.Button(btns, text="Refresh", command=self.refresh).pack(side="left", padx=6)
        ttk.Button(btns, text="Reset Password", command=self.reset_password).pack(side="left", padx=6)
        ttk.Button(btns, text="Change Role", command=self.change_role).pack(side="left", padx=6)
        ttk.Button(btns, text="Delete", style="Danger.TButton", command=self.delete_selected).pack(side="left", padx=6)

        self.refresh()

    def refresh(self):
        for i in self.tree.get_children(): self.tree.delete(i)
        for (_id, email, name, role, created) in db.list_lecturers():
            self.tree.insert("", "end", values=(email, name, role, created))

    def _selected_email(self) -> Optional[str]:
        sel = self.tree.selection()
        if not sel: return None
        return self.tree.item(sel[0])["values"][0]

    def add_lecturer(self):
        fn, em, pw, role = self.fn.get().strip(), self.em.get().strip(), self.pw.get().strip(), self.role.get().strip()
        if not (fn and em and pw):
            messagebox.showwarning("Missing","Fill all fields."); return
        try:
            db.create_lecturer(em, fn, pw, role=role)
            toast(self, f"Added {fn}"); self.fn.delete(0,"end"); self.em.delete(0,"end"); self.pw.delete(0,"end"); self.role.set("lecturer")
            self.refresh()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def reset_password(self):
        em = self._selected_email()
        if not em: messagebox.showwarning("Select","Select a lecturer."); return
        new = simpledialog.askstring("Reset Password", f"Enter new password for {em}:", show="*")
        if not new: return
        try:
            db.update_lecturer_password(em, new)
            toast(self, "Password updated")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def change_role(self):
        em = self._selected_email()
        if not em: messagebox.showwarning("Select","Select a lecturer."); return
        role = simpledialog.askstring("Change Role", "Enter new role: admin or lecturer")
        if not role or role not in ("admin","lecturer"):
            messagebox.showwarning("Invalid","Role must be 'admin' or 'lecturer'."); return
        try:
            db.update_lecturer_role(em, role)
            toast(self, "Role updated"); self.refresh()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def delete_selected(self):
        em = self._selected_email()
        if not em: messagebox.showwarning("Select","Select a lecturer."); return
        if messagebox.askyesno("Confirm", f"Delete lecturer {em}?"):
            try:
                if db.delete_lecturer(em):
                    toast(self, "Deleted"); self.refresh()
                else:
                    messagebox.showerror("Error","Lecturer not found.")
            except Exception as e:
                messagebox.showerror("Error", str(e))

# Enrol
class EnrolWindow(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master); set_style(self)
        self.title("Enrol User"); center_window(self, 780, 560, resizable=True)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.face_app = get_face_app()
        wrap = ttk.Frame(self, style="Card.TFrame", padding=16); wrap.pack(fill="both", expand=True, padx=18, pady=18)
        form = ttk.Frame(wrap); form.pack(fill="x", pady=(0,10))
        ttk.Label(form, text="Matric No:").grid(row=0, column=0, sticky="w"); self.ent_matric = ttk.Entry(form, width=28); self.ent_matric.grid(row=0, column=1, padx=8, pady=6)
        ttk.Label(form, text="Full Name:").grid(row=1, column=0, sticky="w"); self.ent_name = ttk.Entry(form, width=28); self.ent_name.grid(row=1, column=1, padx=8, pady=6)
        self.lbl_preview = ttk.Label(wrap, text="Camera preview will appear here"); self.lbl_preview.pack(fill="both", expand=True, pady=10)
        ctr = ttk.Frame(wrap); ctr.pack()
        self.btn_start = ttk.Button(ctr, text="Start Camera", style="Accent.TButton", command=self.start_camera); self.btn_start.grid(row=0, column=0, padx=6)
        self.btn_cap = ttk.Button(ctr, text="Capture & Save", command=self.capture_and_save, state="disabled"); self.btn_cap.grid(row=0, column=1, padx=6)
        self.btn_stop = ttk.Button(ctr, text="Stop", command=self.stop_camera); self.btn_stop.grid(row=0, column=2, padx=6)
        self.note = ttk.Label(wrap, text="", foreground="#0a7"); self.note.pack(pady=(8,0))
        self.cap=None; self.running=False; self.frame=None

    def start_camera(self):
        if self.running: return
        self.cap = cv2.VideoCapture(0)
        if not self.cap.isOpened(): messagebox.showerror("Camera","Could not open camera."); return
        self.running=True; self.btn_cap.config(state="normal"); self._loop()

    def stop_camera(self):
        self.running=False; self.btn_cap.config(state="disabled")
        if self.cap: self.cap.release(); self.cap=None

    def on_close(self): self.stop_camera(); self.destroy()

    def _loop(self):
        if not self.running: return
        ok, frame = self.cap.read()
        if ok:
            self.frame = frame.copy()
            h,w = frame.shape[:2]
            cv2.rectangle(frame,(w//6,h//6),(w-w//6,h-h//6),(0,255,0),2)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb)
            if img.width>720:
                r=720/img.width; img=img.resize((int(img.width*r), int(img.height*r)))
            imgtk = ImageTk.PhotoImage(image=img)
            self.lbl_preview.imgtk=imgtk; self.lbl_preview.configure(image=imgtk)
        self.after(15, self._loop)

    def capture_and_save(self):
        try:
            if self.frame is None:
                messagebox.showwarning("Capture", "Start the camera first."); return

            m = self.ent_matric.get().strip()
            n = self.ent_name.get().strip()
            if not (m and n):
                messagebox.showwarning("Missing", "Enter both Matric No and Full Name."); return

            faces = self.face_app.get(self.frame)
            if not faces:
                messagebox.showerror("Enrol", "No face detected. Align inside the green box and try again."); return

            faces.sort(key=lambda f: (f.bbox[2]-f.bbox[0])*(f.bbox[3]-f.bbox[1]), reverse=True)
            fvec = faces[0].normed_embedding.astype(np.float32)

            ivec = iris_code_from_frame(self.frame)  

            uid = db.upsert_user(m, n, fvec, ivec)

            
            db.normalize_user_vectors()

            total = len(db.get_users())
            toast(self, f"Enrolled: {n}")
            messagebox.showinfo("Enrol", f"Enrolled ✓\nID: {uid}\nName: {n}\nUsers in DB: {total}")
            self.ent_matric.delete(0, "end"); self.ent_name.delete(0, "end")

        except Exception as e:
            messagebox.showerror("Enrol Error", f"{type(e).__name__}: {e}")

# Users view
class UsersWindow(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master); set_style(self)
        self.title("Enrolled Students"); center_window(self, 560, 520)
        wrap = ttk.Frame(self, style="Card.TFrame", padding=16); wrap.pack(fill="both", expand=True, padx=18, pady=18)
        top = ttk.Frame(wrap); top.pack(fill="x", pady=(0,8))
        ttk.Label(top, text="Search:").pack(side="left")
        self.q = tk.StringVar(); ttk.Entry(top, textvariable=self.q, width=30).pack(side="left", padx=6)
        ttk.Button(top, text="Find", command=self.refresh).pack(side="left", padx=4)
        cols=("matric","name")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", height=16)
        self.tree.heading("matric", text="Matric No"); self.tree.heading("name", text="Full Name")
        self.tree.column("matric", width=160); self.tree.column("name", width=300)
        self.tree.pack(fill="both", expand=True)
        btns = ttk.Frame(wrap); btns.pack(pady=10)
        ttk.Button(btns, text="Refresh", command=self.refresh).pack(side="left", padx=6)
        ttk.Button(btns, text="Delete Selected", style="Danger.TButton", command=self.delete_selected).pack(side="left", padx=6)
        self.refresh()

    def refresh(self):
        for i in self.tree.get_children(): self.tree.delete(i)
        users = db.get_users(); q = self.q.get().strip().lower()
        for (_uid, m, n, _f, _i) in users:
            if q and (q not in m.lower() and q not in n.lower()): continue
            self.tree.insert("", "end", values=(m,n))

    def delete_selected(self):
        sel = self.tree.selection()
        if not sel: messagebox.showwarning("Delete","No user selected."); return
        m = self.tree.item(sel[0])["values"][0]
        if messagebox.askyesno("Confirm delete", f"Delete user {m}? This removes attendance logs too."):
            if db.delete_user(m): toast(self, f"Deleted: {m}"); self.refresh()
            else: messagebox.showerror("Error", f"User {m} not found.")

# main controls
def set_status(text: str):
    status_var.set(text)

def start_attendance():
    """Start mainapp.py; write stdout/stderr to app.log; show error if it dies."""
    global attendance_proc, current_user, btn_start, btn_stop, iris_var
    if current_user is None:
        messagebox.showwarning("Sign in required","Please sign in first."); return

    script = ROOT / "mainapp.py"
    if not script.exists():
        messagebox.showerror("Error","mainapp.py not found."); return

    if attendance_proc and attendance_proc.poll() is None:
        messagebox.showinfo("Running","Attendance is already running."); return

    try: db.normalize_user_vectors()
    except Exception: pass

    env = dict(**os.environ)
    env["ENABLE_IRIS"] = "1" if (iris_var and iris_var.get()) else "0"
    env["SESSION_LABEL"] = session_var.get().strip()
    env["LECTURER_EMAIL"] = current_user.get("email","")
    env["LECTURER_NAME"]  = current_user.get("full_name","")
    env["LECTURER_ROLE"]  = current_user.get("role","lecturer")

    log_path = ROOT / "app.log"
    try:
        log_file = open(log_path, "w", buffering=1, encoding="utf-8", errors="ignore")
    except Exception:
        log_file = open(log_path, "wb")

    try:
        btn_start.config(state="disabled"); btn_stop.config(state="normal")
        set_status("Starting attendance...")
        globals()['attendance_proc'] = subprocess.Popen(
            [sys.executable, str(script)],
            cwd=str(ROOT), env=env,
            stdout=log_file, stderr=subprocess.STDOUT
        )
        time.sleep(1.5)
        if attendance_proc.poll() is not None:
            btn_start.config(state="normal"); btn_stop.config(state="disabled")
            set_status("Attendance failed to start.")
            messagebox.showerror("Attendance Error", f"'mainapp.py' exited immediately.\nSee log: {log_path}")
        else:
            set_status("Attendance started. Close the camera window to stop, or press 'Stop Attendance'.")
    except Exception as e:
        btn_start.config(state="normal"); btn_stop.config(state="disabled")
        set_status("Could not start attendance.")
        messagebox.showerror("Error", str(e))

def stop_attendance():
    global attendance_proc, btn_start, btn_stop
    if attendance_proc and attendance_proc.poll() is None:
        attendance_proc.terminate(); attendance_proc=None
        set_status("Attendance stopped."); toast(root,"Attendance stopped")
    else:
        set_status("Attendance was not running.")
    btn_start.config(state="normal"); btn_stop.config(state="disabled")

def export_logs():
    script = ROOT / "export.py"
    if not script.exists():
        messagebox.showerror("Error","export.py not found."); return
    try:
        subprocess.run([sys.executable, str(script)], cwd=str(ROOT), check=True)
        export_dir = ROOT / "AttendanceLogs"
        if export_dir.exists():
            try: os.startfile(export_dir)
            except Exception: pass
        toast(root,"Logs exported"); set_status("Logs exported to AttendanceLogs/")
    except subprocess.CalledProcessError as e:
        messagebox.showerror("Export error", str(e))

def sign_out():
    global current_user
    if attendance_proc and attendance_proc.poll() is None:
        if not messagebox.askyesno("Attendance running", "Stop attendance and sign out?"):
            return
        stop_attendance()
    current_user = None
    root.withdraw()
    LoginWindow(root, on_success=on_login_success)

def build_main(root: tk.Tk):
    global session_var, btn_start, btn_stop, status_var, iris_var

    for w in root.winfo_children():
        try: w.destroy()
        except Exception: pass

    root.title("Real-Time Multimodal Biometric Attendance System")
    set_style(root)
    center_window(root, 780, 640)

    menubar = tk.Menu(root)
    account_menu = tk.Menu(menubar, tearoff=0)
    account_menu.add_command(label="Change My Password", command=lambda: ChangePasswordWindow(root, current_user['email']))
    account_menu.add_separator()
    account_menu.add_command(label="Sign Out", command=sign_out)
    menubar.add_cascade(label="Account", menu=account_menu)

    if current_user and current_user.get("role") == "admin":
        admin_menu = tk.Menu(menubar, tearoff=0)
        admin_menu.add_command(label="Manage Lecturers", command=lambda: ManageLecturersWindow(root))
        menubar.add_cascade(label="Admin", menu=admin_menu)
    root.config(menu=menubar)

    ttk.Label(root, text="Real-Time Biometric Attendance System", style="Hero.TLabel").pack(pady=(18,4))
    ttk.Label(root,
              text=f"Signed in: {current_user['full_name']} · {current_user['email']} ({current_user['role']})",
              style="Status.TLabel").pack()

    card = ttk.Frame(root, style="Card.TFrame", padding=18); card.pack(padx=22, pady=10, fill="x")
    ttk.Label(card, text="Session label (optional):").pack(anchor="w")
    session_var = tk.StringVar(value="")
    ttk.Entry(card, textvariable=session_var).pack(fill="x", pady=(0,8))

    iris_var = tk.BooleanVar(value=False)
    ttk.Checkbutton(card, text="Use Iris in Live Attendance (slower)", variable=iris_var)\
        .pack(anchor="w", pady=(0,8))

    actions = ttk.Frame(card); actions.pack(pady=8, fill="x")
    ttk.Button(actions, text="Enrol Student (camera)", width=28, command=lambda: EnrolWindow(root), style="Accent.TButton").pack(pady=6)
    ttk.Button(actions, text="View Enrolled Students", width=28, command=lambda: UsersWindow(root)).pack(pady=6)
    btn_start = ttk.Button(actions, text="Start Attendance", width=28, command=start_attendance, style="Accent.TButton"); btn_start.pack(pady=6)
    btn_stop  = ttk.Button(actions, text="Stop Attendance",  width=28, command=stop_attendance, state="disabled"); btn_stop.pack(pady=6)
    ttk.Button(actions, text="Export Logs", width=28, command=export_logs).pack(pady=6)

    ttk.Separator(root, orient="horizontal").pack(fill="x", padx=22, pady=(8,0))
    status_var = tk.StringVar(value=f"DB: {db.DB_PATH}")
    ttk.Label(root, textvariable=status_var, style="Status.TLabel").pack(side="left", padx=22, pady=10)

def on_login_success():
    
    try:
        n = db.normalize_user_vectors()
        if n: print(f"[DB] normalized {n} row(s)")
    except Exception as e:
        print("[DB] normalize skipped:", e)
    build_main(root)
    root.deiconify()

# app entry
if __name__ == "__main__":
    db.init_db()
    root = tk.Tk()
    root.withdraw()
    set_style(root)
    LoginWindow(root, on_success=on_login_success)
    root.mainloop()
