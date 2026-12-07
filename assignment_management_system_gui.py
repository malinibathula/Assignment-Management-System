"""
ASSIGNMENT MANAGEMENT SYSTEM (Desktop GUI)
Run with Python 3 in Thonny. Uses only Python standard-library modules.

Default administrator login:
    Username: admin
    Password: admin123

Students and teachers can create their own accounts from the Register button.
This is a local desktop prototype: uploaded files remain at their selected locations.
"""

import os
import shutil
import sqlite3
import hashlib
import hmac
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

DB_NAME = "assignment_management.db"

BG = "#F3F6FB"
NAVY = "#172554"
BLUE = "#2563EB"
LIGHT_BLUE = "#DBEAFE"
WHITE = "#FFFFFF"
TEXT = "#1E293B"
MUTED = "#64748B"
GREEN = "#15803D"
RED = "#B91C1C"


def hash_password(password):
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def parse_date(value):
    """Accept YYYY-MM-DD or YYYY-MM-DD HH:MM."""
    value = value.strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            pass
    raise ValueError("Use YYYY-MM-DD or YYYY-MM-DD HH:MM for the due date.")


class Database:
    def __init__(self):
        self.conn = sqlite3.connect(DB_NAME)
        self.conn.row_factory = sqlite3.Row
        self.create_tables()
        self.seed_admin()

    def create_tables(self):
        cur = self.conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                full_name TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('Admin','Teacher','Student')),
                email TEXT DEFAULT '',
                department TEXT DEFAULT '',
                class_name TEXT DEFAULT ''
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                course TEXT NOT NULL,
                class_name TEXT NOT NULL,
                description TEXT NOT NULL,
                max_marks REAL NOT NULL,
                due_date TEXT NOT NULL,
                reference_file TEXT DEFAULT '',
                teacher_id INTEGER NOT NULL,
                created_on TEXT NOT NULL,
                FOREIGN KEY(teacher_id) REFERENCES users(id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS submissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                assignment_id INTEGER NOT NULL,
                student_id INTEGER NOT NULL,
                file_path TEXT NOT NULL,
                submitted_on TEXT NOT NULL,
                status TEXT NOT NULL,
                marks REAL,
                feedback TEXT DEFAULT '',
                graded_on TEXT DEFAULT '',
                UNIQUE(assignment_id, student_id),
                FOREIGN KEY(assignment_id) REFERENCES assignments(id),
                FOREIGN KEY(student_id) REFERENCES users(id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                message TEXT NOT NULL,
                sent_on TEXT NOT NULL,
                read_status TEXT DEFAULT 'Unread',
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)
        self.conn.commit()

    def seed_admin(self):
        self.conn.execute("""
            INSERT OR IGNORE INTO users
            (username,password,full_name,role,email)
            VALUES (?,?,?,?,?)
        """, ("admin", hash_password("admin123"), "System Administrator",
              "Admin", "admin@ams.local"))
        self.conn.commit()

    def notify(self, user_id, message):
        self.conn.execute(
            "INSERT INTO notifications(user_id,message,sent_on) VALUES(?,?,?)",
            (user_id, message, now_text())
        )
        self.conn.commit()

    def close(self):
        self.conn.close()


class AssignmentManagementSystem:
    def __init__(self, root):
        self.root = root
        self.db = Database()
        self.user = None
        self.selected_reference = ""
        self.selected_submission_file = ""

        self.root.title("Assignment Management System")
        self.root.geometry("1180x740")
        self.root.minsize(980, 620)
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.style = ttk.Style()
        try:
            self.style.theme_use("clam")
        except tk.TclError:
            pass
        self.style.configure("Treeview", rowheight=28, font=("Segoe UI", 9))
        self.style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))
        self.style.configure("TNotebook.Tab", padding=(15, 8),
                             font=("Segoe UI", 9, "bold"))
        self.show_login()

    # ---------------------- General UI helpers ----------------------
    def clear(self):
        for widget in self.root.winfo_children():
            widget.destroy()

    def heading(self, parent, title, subtitle=""):
        tk.Label(parent, text=title, bg=BG, fg=NAVY,
                 font=("Segoe UI", 21, "bold")).pack(anchor="w", padx=24, pady=(20, 2))
        if subtitle:
            tk.Label(parent, text=subtitle, bg=BG, fg=MUTED,
                     font=("Segoe UI", 10)).pack(anchor="w", padx=25, pady=(0, 12))

    def make_button(self, parent, text, command, color=BLUE, width=None):
        return tk.Button(parent, text=text, command=command, bg=color, fg=WHITE,
                         activebackground=color, activeforeground=WHITE,
                         relief="flat", cursor="hand2", font=("Segoe UI", 9, "bold"),
                         padx=14, pady=8, width=width)

    def make_entry(self, parent, label, show=None):
        frame = tk.Frame(parent, bg=WHITE)
        tk.Label(frame, text=label, bg=WHITE, fg=TEXT,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(7, 4))
        entry = tk.Entry(frame, font=("Segoe UI", 10), relief="solid",
                         bd=1, show=show)
        entry.pack(fill="x", ipady=7)
        return frame, entry

    def make_tree(self, parent, columns, headings, widths=None):
        wrap = tk.Frame(parent, bg=WHITE)
        wrap.pack(fill="both", expand=True, padx=15, pady=10)
        tree = ttk.Treeview(wrap, columns=columns, show="headings")
        for i, (col, title) in enumerate(zip(columns, headings)):
            tree.heading(col, text=title)
            tree.column(col, width=(widths[i] if widths else 130),
                        anchor="w")
        yscroll = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        xscroll = ttk.Scrollbar(wrap, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        return tree

    # ---------------------- Login and registration ----------------------
    def show_login(self):
        self.clear()
        outer = tk.Frame(self.root, bg=BG)
        outer.pack(expand=True, fill="both")
        card = tk.Frame(outer, bg=WHITE, padx=42, pady=32,
                        highlightbackground="#D9E2F0", highlightthickness=1)
        card.place(relx=0.5, rely=0.5, anchor="center", width=430)

        tk.Label(card, text="AMS", bg=WHITE, fg=BLUE,
                 font=("Segoe UI", 30, "bold")).pack()
        tk.Label(card, text="ASSIGNMENT MANAGEMENT SYSTEM", bg=WHITE,
                 fg=NAVY, font=("Segoe UI", 12, "bold")).pack(pady=(0, 5))
        tk.Label(card, text="Sign in to continue", bg=WHITE, fg=MUTED,
                 font=("Segoe UI", 10)).pack(pady=(0, 18))

        user_frame, self.login_username = self.make_entry(card, "Username")
        user_frame.pack(fill="x", pady=5)
        pass_frame, self.login_password = self.make_entry(card, "Password", show="*")
        pass_frame.pack(fill="x", pady=5)
        self.make_button(card, "LOGIN", self.login, width=25).pack(fill="x", pady=(18, 8))
        tk.Button(card, text="Create a student / teacher account",
                  command=self.show_register, bg=WHITE, fg=BLUE,
                  relief="flat", cursor="hand2",
                  font=("Segoe UI", 9, "underline")).pack()
        tk.Label(card, text="Admin demo: admin  |  admin123",
                 bg=WHITE, fg=MUTED, font=("Segoe UI", 8)).pack(pady=(18, 0))

    def login(self):
        username = self.login_username.get().strip()
        password = self.login_password.get()
        row = self.db.conn.execute(
            "SELECT * FROM users WHERE username=? AND password=?",
            (username, hash_password(password))
        ).fetchone()
        if not row:
            messagebox.showerror("Login failed", "Incorrect username or password.")
            return
        self.user = dict(row)
        self.show_dashboard()

    def show_register(self):
        self.clear()
        self.heading(self.root, "Create Account", "Register as a student or teacher.")
        card = tk.Frame(self.root, bg=WHITE, padx=28, pady=22)
        card.pack(padx=30, pady=10, fill="x")

        self.reg_vars = {}
        fields = [
            ("Full name", "full_name"), ("Username", "username"),
            ("Password", "password"), ("Email", "email"),
            ("Department (teacher)", "department"),
            ("Class / Section (student)", "class_name")
        ]
        grid = tk.Frame(card, bg=WHITE)
        grid.pack(fill="x")
        for index, (label, key) in enumerate(fields):
            r, c = divmod(index, 2)
            cell = tk.Frame(grid, bg=WHITE)
            cell.grid(row=r, column=c, sticky="ew", padx=10, pady=7)
            tk.Label(cell, text=label, bg=WHITE, fg=TEXT,
                     font=("Segoe UI", 9, "bold")).pack(anchor="w")
            entry = tk.Entry(cell, font=("Segoe UI", 10), relief="solid", bd=1,
                             show="*" if key == "password" else "")
            entry.pack(fill="x", ipady=6, pady=(4, 0))
            self.reg_vars[key] = entry
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        role_row = tk.Frame(card, bg=WHITE)
        role_row.pack(fill="x", padx=10, pady=10)
        tk.Label(role_row, text="Account type", bg=WHITE, fg=TEXT,
                 font=("Segoe UI", 9, "bold")).pack(side="left")
        self.reg_role = tk.StringVar(value="Student")
        ttk.Combobox(role_row, textvariable=self.reg_role,
                     values=["Student", "Teacher"], state="readonly",
                     width=18).pack(side="left", padx=15)

        buttons = tk.Frame(card, bg=WHITE)
        buttons.pack(anchor="w", padx=10, pady=10)
        self.make_button(buttons, "REGISTER", self.register).pack(side="left", padx=(0, 8))
        self.make_button(buttons, "BACK TO LOGIN", self.show_login,
                         color=NAVY).pack(side="left")

    def register(self):
        values = {key: entry.get().strip() for key, entry in self.reg_vars.items()}
        role = self.reg_role.get()
        if not values["full_name"] or not values["username"] or not values["password"]:
            messagebox.showwarning("Missing details", "Name, username and password are required.")
            return
        if len(values["password"]) < 4:
            messagebox.showwarning("Password", "Use a password with at least 4 characters.")
            return
        try:
            self.db.conn.execute("""
                INSERT INTO users(username,password,full_name,role,email,department,class_name)
                VALUES(?,?,?,?,?,?,?)
            """, (values["username"], hash_password(values["password"]),
                  values["full_name"], role, values["email"],
                  values["department"], values["class_name"]))
            self.db.conn.commit()
            messagebox.showinfo("Success", "Account created. You can now log in.")
            self.show_login()
        except sqlite3.IntegrityError:
            messagebox.showerror("Registration failed", "That username is already in use.")

    # ---------------------- Dashboard shell ----------------------
    def show_dashboard(self):
        self.clear()
        top = tk.Frame(self.root, bg=NAVY, height=66)
        top.pack(fill="x")
        top.pack_propagate(False)
        tk.Label(top, text="AMS  |  Assignment Management System",
                 bg=NAVY, fg=WHITE, font=("Segoe UI", 14, "bold")).pack(
                     side="left", padx=22)
        tk.Label(top, text=f"{self.user['full_name']}  •  {self.user['role']}",
                 bg=NAVY, fg="#DBEAFE", font=("Segoe UI", 9)).pack(side="right", padx=12)
        self.make_button(top, "LOG OUT", self.logout, color="#334155").pack(
            side="right", padx=15, pady=12)

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=16, pady=14)

        role = self.user["role"]
        if role == "Teacher":
            self.teacher_tab()
            self.teacher_submissions_tab()
            self.notifications_tab()
        elif role == "Student":
            self.student_assignments_tab()
            self.student_results_tab()
            self.notifications_tab()
        else:
            self.admin_users_tab()
            self.admin_reports_tab()
            self.notifications_tab()

    def logout(self):
        self.user = None
        self.show_login()

    # ---------------------- Teacher: create assignments ----------------------
    def teacher_tab(self):
        tab = tk.Frame(self.notebook, bg=BG)
        self.notebook.add(tab, text="Create Assignment")
        self.heading(tab, "Create Assignment",
                     "Post assignment instructions, class, marks and deadline.")
        card = tk.Frame(tab, bg=WHITE, padx=22, pady=16)
        card.pack(fill="x", padx=22, pady=4)

        self.assignment_vars = {}
        fields = [
            ("Assignment title", "title"),
            ("Course / Subject", "course"),
            ("Class / Section", "class_name"),
            ("Maximum marks", "max_marks"),
            ("Due date (YYYY-MM-DD or YYYY-MM-DD HH:MM)", "due_date")
        ]
        for label, key in fields:
            line = tk.Frame(card, bg=WHITE)
            line.pack(fill="x", pady=5)
            tk.Label(line, text=label, bg=WHITE, fg=TEXT,
                     width=42, anchor="w",
                     font=("Segoe UI", 9, "bold")).pack(side="left")
            entry = tk.Entry(line, font=("Segoe UI", 10), relief="solid", bd=1)
            entry.pack(side="left", fill="x", expand=True, ipady=5)
            self.assignment_vars[key] = entry

        tk.Label(card, text="Instructions / Description", bg=WHITE, fg=TEXT,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(8, 4))
        self.assignment_description = tk.Text(card, height=4, font=("Segoe UI", 10),
                                               relief="solid", bd=1, wrap="word")
        self.assignment_description.pack(fill="x")

        file_line = tk.Frame(card, bg=WHITE)
        file_line.pack(fill="x", pady=9)
        self.reference_label = tk.Label(file_line, text="No reference file selected",
                                        bg=WHITE, fg=MUTED)
        self.reference_label.pack(side="left", padx=8)
        self.make_button(file_line, "ATTACH REFERENCE FILE", self.choose_reference,
                         color=NAVY).pack(side="right")
        self.make_button(card, "PUBLISH ASSIGNMENT", self.create_assignment).pack(
            anchor="e", pady=(8, 0))

    def choose_reference(self):
        path = filedialog.askopenfilename(title="Select reference file")
        if path:
            self.selected_reference = path
            self.reference_label.config(text=os.path.basename(path), fg=GREEN)

    def create_assignment(self):
        v = {key: entry.get().strip() for key, entry in self.assignment_vars.items()}
        description = self.assignment_description.get("1.0", "end").strip()
        if not all(v.values()) or not description:
            messagebox.showwarning("Missing details", "Please complete all assignment fields.")
            return
        try:
            max_marks = float(v["max_marks"])
            if max_marks <= 0:
                raise ValueError
            due = parse_date(v["due_date"]).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError as exc:
            messagebox.showerror("Invalid input", str(exc) or "Maximum marks must be a positive number.")
            return

        cur = self.db.conn.cursor()
        cur.execute("""
            INSERT INTO assignments
            (title,course,class_name,description,max_marks,due_date,reference_file,teacher_id,created_on)
            VALUES(?,?,?,?,?,?,?,?,?)
        """, (v["title"], v["course"], v["class_name"], description, max_marks,
              due, self.selected_reference, self.user["id"], now_text()))
        assignment_id = cur.lastrowid
        students = self.db.conn.execute(
            "SELECT id FROM users WHERE role='Student' AND (class_name=? OR class_name='')",
            (v["class_name"],)
        ).fetchall()
        for student in students:
            self.db.notify(student["id"], f"New assignment: {v['title']} ({v['course']})")
        self.db.conn.commit()

        messagebox.showinfo("Published", f"Assignment #{assignment_id} published successfully.")
        for entry in self.assignment_vars.values():
            entry.delete(0, "end")
        self.assignment_description.delete("1.0", "end")
        self.selected_reference = ""
        self.reference_label.config(text="No reference file selected", fg=MUTED)

    # ---------------------- Teacher: review and grade ----------------------
    def teacher_submissions_tab(self):
        tab = tk.Frame(self.notebook, bg=BG)
        self.notebook.add(tab, text="Submissions & Grading")
        self.heading(tab, "Submissions & Grading",
                     "Select a submission to review, enter marks and provide feedback.")
        tree = self.make_tree(tab,
            ("sid", "assignment", "student", "submitted", "status", "marks"),
            ("ID", "Assignment", "Student", "Submitted on", "Status", "Marks"),
            (55, 220, 150, 155, 100, 75))
        self.teacher_submission_tree = tree
        rows = self.db.conn.execute("""
            SELECT s.id, a.title, u.full_name, s.submitted_on, s.status, s.marks, s.file_path
            FROM submissions s
            JOIN assignments a ON a.id=s.assignment_id
            JOIN users u ON u.id=s.student_id
            WHERE a.teacher_id=?
            ORDER BY s.submitted_on DESC
        """, (self.user["id"],)).fetchall()
        for row in rows:
            tree.insert("", "end", values=(
                row["id"], row["title"], row["full_name"], row["submitted_on"],
                row["status"], "" if row["marks"] is None else row["marks"]
            ))
        controls = tk.Frame(tab, bg=BG)
        controls.pack(fill="x", padx=22, pady=5)
        self.make_button(controls, "OPEN SELECTED FILE", self.open_submission,
                         color=NAVY).pack(side="left", padx=(0, 8))
        self.make_button(controls, "GRADE SELECTED", self.grade_submission).pack(side="left")

    def selected_submission_id(self):
        selection = self.teacher_submission_tree.selection()
        if not selection:
            messagebox.showwarning("Select submission", "Please select a submission first.")
            return None
        return int(self.teacher_submission_tree.item(selection[0], "values")[0])

    def open_submission(self):
        sid = self.selected_submission_id()
        if sid is None:
            return
        row = self.db.conn.execute(
            "SELECT file_path FROM submissions WHERE id=?", (sid,)
        ).fetchone()
        path = row["file_path"]
        if not os.path.isfile(path):
            messagebox.showerror("File not found", "The submitted file could not be found.")
            return
        try:
            os.startfile(path)
        except AttributeError:
            import subprocess, sys
            if sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])

    def grade_submission(self):
        sid = self.selected_submission_id()
        if sid is None:
            return
        row = self.db.conn.execute("""
            SELECT s.id, s.student_id, s.assignment_id, a.title, a.max_marks
            FROM submissions s JOIN assignments a ON a.id=s.assignment_id
            WHERE s.id=? AND a.teacher_id=?
        """, (sid, self.user["id"])).fetchone()
        if not row:
            messagebox.showerror("Error", "Submission not found.")
            return

        win = tk.Toplevel(self.root)
        win.title("Grade Submission")
        win.geometry("440x350")
        win.configure(bg=WHITE)
        win.transient(self.root)
        win.grab_set()
        tk.Label(win, text=f"Grade: {row['title']}", bg=WHITE, fg=NAVY,
                 font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=22, pady=(20, 5))
        tk.Label(win, text=f"Maximum marks: {row['max_marks']}", bg=WHITE,
                 fg=MUTED).pack(anchor="w", padx=22)
        tk.Label(win, text="Marks obtained", bg=WHITE, fg=TEXT).pack(
            anchor="w", padx=22, pady=(18, 4))
        marks_entry = tk.Entry(win, font=("Segoe UI", 11))
        marks_entry.pack(fill="x", padx=22, ipady=6)
        tk.Label(win, text="Feedback", bg=WHITE, fg=TEXT).pack(
            anchor="w", padx=22, pady=(12, 4))
        feedback = tk.Text(win, height=5, font=("Segoe UI", 10))
        feedback.pack(fill="both", expand=True, padx=22)

        def save_grade():
            try:
                marks = float(marks_entry.get().strip())
                if marks < 0 or marks > float(row["max_marks"]):
                    raise ValueError
            except ValueError:
                messagebox.showerror("Invalid marks",
                    f"Enter marks between 0 and {row['max_marks']}.", parent=win)
                return
            comment = feedback.get("1.0", "end").strip()
            self.db.conn.execute("""
                UPDATE submissions SET marks=?, feedback=?, graded_on=? WHERE id=?
            """, (marks, comment, now_text(), sid))
            self.db.notify(row["student_id"],
                           f"Your assignment '{row['title']}' has been graded. Marks: {marks}/{row['max_marks']}")
            self.db.conn.commit()
            win.destroy()
            messagebox.showinfo("Saved", "Marks and feedback have been published.")
            self.show_dashboard()

        self.make_button(win, "SAVE GRADE", save_grade).pack(pady=12)

    # ---------------------- Student: assignments and submission ----------------------
    def student_assignments_tab(self):
        tab = tk.Frame(self.notebook, bg=BG)
        self.notebook.add(tab, text="My Assignments")
        self.heading(tab, "My Assignments", "View tasks, deadlines and submit your work.")
        tree = self.make_tree(tab,
            ("id", "title", "course", "class", "due", "marks", "submission"),
            ("ID", "Assignment", "Course", "Class", "Due date", "Max marks", "My status"),
            (50, 190, 120, 100, 155, 85, 110))
        self.student_assignment_tree = tree
        rows = self.db.conn.execute("""
            SELECT a.*, s.status AS submission_status
            FROM assignments a
            LEFT JOIN submissions s ON s.assignment_id=a.id AND s.student_id=?
            WHERE a.class_name=? OR a.class_name='All'
            ORDER BY a.due_date
        """, (self.user["id"], self.user["class_name"])).fetchall()
        for row in rows:
            tree.insert("", "end", values=(
                row["id"], row["title"], row["course"], row["class_name"],
                row["due_date"], row["max_marks"],
                row["submission_status"] or "Not submitted"
            ))
        controls = tk.Frame(tab, bg=BG)
        controls.pack(fill="x", padx=22, pady=6)
        self.make_button(controls, "VIEW INSTRUCTIONS", self.view_assignment,
                         color=NAVY).pack(side="left", padx=(0, 8))
        self.make_button(controls, "OPEN REFERENCE FILE", self.open_reference,
                         color=NAVY).pack(side="left", padx=(0, 8))
        self.make_button(controls, "SUBMIT / RESUBMIT FILE", self.submit_assignment).pack(
            side="left")

    def selected_assignment(self):
        selection = self.student_assignment_tree.selection()
        if not selection:
            messagebox.showwarning("Select assignment", "Please select an assignment first.")
            return None
        aid = int(self.student_assignment_tree.item(selection[0], "values")[0])
        return self.db.conn.execute(
            "SELECT * FROM assignments WHERE id=?", (aid,)
        ).fetchone()

    def view_assignment(self):
        row = self.selected_assignment()
        if row is None:
            return
        messagebox.showinfo(row["title"],
            f"Course: {row['course']}\nClass: {row['class_name']}\n"
            f"Due: {row['due_date']}\nMaximum marks: {row['max_marks']}\n\n"
            f"Instructions:\n{row['description']}")

    def open_reference(self):
        row = self.selected_assignment()
        if row is None:
            return
        path = row["reference_file"]
        if not path:
            messagebox.showinfo("Reference file", "No reference file was attached.")
            return
        if not os.path.isfile(path):
            messagebox.showerror("File not found", "The reference file is unavailable.")
            return
        try:
            os.startfile(path)
        except AttributeError:
            import subprocess, sys
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])

    def submit_assignment(self):
        row = self.selected_assignment()
        if row is None:
            return
        path = filedialog.askopenfilename(title="Choose your assignment file")
        if not path:
            return
        submitted = datetime.now()
        due = datetime.strptime(row["due_date"], "%Y-%m-%d %H:%M:%S")
        status = "Late" if submitted > due else "On time"
        timestamp = submitted.strftime("%Y-%m-%d %H:%M:%S")
        self.db.conn.execute("""
            INSERT INTO submissions(assignment_id,student_id,file_path,submitted_on,status)
            VALUES(?,?,?,?,?)
            ON CONFLICT(assignment_id,student_id) DO UPDATE SET
                file_path=excluded.file_path,
                submitted_on=excluded.submitted_on,
                status=excluded.status,
                marks=NULL, feedback='', graded_on=''
        """, (row["id"], self.user["id"], path, timestamp, status))
        teacher = self.db.conn.execute(
            "SELECT teacher_id FROM assignments WHERE id=?", (row["id"],)
        ).fetchone()
        self.db.notify(teacher["teacher_id"],
                       f"{self.user['full_name']} submitted '{row['title']}' ({status}).")
        self.db.conn.commit()
        messagebox.showinfo("Submission saved", f"Your file was submitted.\nStatus: {status}")
        self.show_dashboard()

    # ---------------------- Student: marks and feedback ----------------------
    def student_results_tab(self):
        tab = tk.Frame(self.notebook, bg=BG)
        self.notebook.add(tab, text="Marks & Feedback")
        self.heading(tab, "Marks & Feedback", "Check grades and comments from your teachers.")
        tree = self.make_tree(tab,
            ("assignment", "course", "submitted", "status", "marks", "feedback", "graded"),
            ("Assignment", "Course", "Submitted on", "Status", "Marks", "Feedback", "Graded on"),
            (180, 110, 145, 80, 75, 250, 145))
        rows = self.db.conn.execute("""
            SELECT a.title, a.course, a.max_marks, s.submitted_on, s.status,
                   s.marks, s.feedback, s.graded_on
            FROM submissions s JOIN assignments a ON a.id=s.assignment_id
            WHERE s.student_id=? ORDER BY s.submitted_on DESC
        """, (self.user["id"],)).fetchall()
        for row in rows:
            marks = "" if row["marks"] is None else f"{row['marks']} / {row['max_marks']}"
            tree.insert("", "end", values=(
                row["title"], row["course"], row["submitted_on"], row["status"],
                marks, row["feedback"], row["graded_on"]
            ))

    # ---------------------- Admin ----------------------
    def admin_users_tab(self):
        tab = tk.Frame(self.notebook, bg=BG)
        self.notebook.add(tab, text="User Management")
        self.heading(tab, "User Management", "View registered students, teachers and administrators.")
        tree = self.make_tree(tab,
            ("id", "name", "username", "role", "email", "department", "class"),
            ("ID", "Full name", "Username", "Role", "Email", "Department", "Class"),
            (50, 160, 110, 90, 180, 130, 100))
        rows = self.db.conn.execute(
            "SELECT * FROM users ORDER BY role, full_name"
        ).fetchall()
        for row in rows:
            tree.insert("", "end", values=(
                row["id"], row["full_name"], row["username"], row["role"],
                row["email"], row["department"], row["class_name"]
            ))

    def admin_reports_tab(self):
        tab = tk.Frame(self.notebook, bg=BG)
        self.notebook.add(tab, text="Reports Dashboard")
        self.heading(tab, "Reports Dashboard", "Overview of assignment and submission activity.")
        stats = tk.Frame(tab, bg=BG)
        stats.pack(fill="x", padx=18, pady=8)
        queries = [
            ("Registered users", "SELECT COUNT(*) FROM users"),
            ("Teachers", "SELECT COUNT(*) FROM users WHERE role='Teacher'"),
            ("Students", "SELECT COUNT(*) FROM users WHERE role='Student'"),
            ("Assignments", "SELECT COUNT(*) FROM assignments"),
            ("Submissions", "SELECT COUNT(*) FROM submissions"),
            ("Pending grading", "SELECT COUNT(*) FROM submissions WHERE marks IS NULL")
        ]
        for i, (label, query) in enumerate(queries):
            count = self.db.conn.execute(query).fetchone()[0]
            box = tk.Frame(stats, bg=WHITE, padx=18, pady=16,
                           highlightbackground="#E2E8F0", highlightthickness=1)
            box.grid(row=i // 3, column=i % 3, sticky="nsew", padx=7, pady=7)
            tk.Label(box, text=str(count), bg=WHITE, fg=BLUE,
                     font=("Segoe UI", 24, "bold")).pack()
            tk.Label(box, text=label, bg=WHITE, fg=MUTED,
                     font=("Segoe UI", 9)).pack()
            stats.columnconfigure(i % 3, weight=1)

        tk.Label(tab, text="Assignment-wise submission report",
                 bg=BG, fg=NAVY, font=("Segoe UI", 13, "bold")).pack(
                     anchor="w", padx=25, pady=(20, 2))
        tree = self.make_tree(tab,
            ("id", "title", "course", "class", "total", "submitted", "pending"),
            ("ID", "Assignment", "Course", "Class", "Students", "Submitted", "Pending"),
            (45, 200, 110, 100, 80, 85, 80))
        rows = self.db.conn.execute("""
            SELECT a.id, a.title, a.course, a.class_name,
                   (SELECT COUNT(*) FROM users u WHERE u.role='Student'
                    AND (u.class_name=a.class_name OR u.class_name='')) AS total,
                   (SELECT COUNT(*) FROM submissions s WHERE s.assignment_id=a.id) AS submitted
            FROM assignments a ORDER BY a.id DESC
        """).fetchall()
        for row in rows:
            tree.insert("", "end", values=(
                row["id"], row["title"], row["course"], row["class_name"],
                row["total"], row["submitted"], max(0, row["total"] - row["submitted"])
            ))

    # ---------------------- Notifications ----------------------
    def notifications_tab(self):
        tab = tk.Frame(self.notebook, bg=BG)
        self.notebook.add(tab, text="Notifications")
        self.heading(tab, "Notifications", "Assignment announcements and grading updates.")
        tree = self.make_tree(tab,
            ("message", "sent", "status"),
            ("Message", "Date and time", "Read status"),
            (650, 180, 100))
        rows = self.db.conn.execute("""
            SELECT * FROM notifications WHERE user_id=? ORDER BY sent_on DESC
        """, (self.user["id"],)).fetchall()
        for row in rows:
            tree.insert("", "end", values=(
                row["message"], row["sent_on"], row["read_status"]
            ))
        controls = tk.Frame(tab, bg=BG)
        controls.pack(fill="x", padx=22, pady=5)
        def mark_read():
            self.db.conn.execute(
                "UPDATE notifications SET read_status='Read' WHERE user_id=?",
                (self.user["id"],)
            )
            self.db.conn.commit()
            self.show_dashboard()
        self.make_button(controls, "MARK ALL AS READ", mark_read,
                         color=NAVY).pack(anchor="w")

    def on_close(self):
        self.db.close()
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    app = AssignmentManagementSystem(window)
    window.mainloop()
