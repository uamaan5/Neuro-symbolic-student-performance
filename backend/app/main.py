import os, hashlib, hmac, secrets
from datetime import datetime, timedelta, date
from typing import Optional
import networkx as nx
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel, Field
from .database import Base, engine, SessionLocal
from .models import User, Student, Subject, Assessment, Attendance, Assignment, TeacherApplication, PredictionHistory

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Neuro-Symbolic Student Performance System", description="Student analytics and explainable AI backend", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel, Field
from typing import Optional
import uvicorn
import threading
import time
import requests

app = FastAPI(
    title="Neuro-Symbolic Student Performance System",
    description="Student analytics and explainable AI backend",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


ACTIVE_SESSIONS = {}
bearer_scheme = HTTPBearer(auto_error=False)


def get_authenticated_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db)
):
    if credentials is None:
        raise HTTPException(status_code=401, detail="Login required")

    token = credentials.credentials
    session = ACTIVE_SESSIONS.get(token)

    if not session:
        raise HTTPException(status_code=401, detail="Invalid session")

    if session["expires_at"] < datetime.utcnow():
        ACTIVE_SESSIONS.pop(token, None)
        raise HTTPException(status_code=401, detail="Session expired")

    user = db.query(User).filter(
        User.id == session["user_id"]
    ).first()

    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    return user


@app.get("/")
def home():
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


@app.get("/api/health")
def health():
    return {"status": "healthy"}


@app.get("/api/students")
def get_students(
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    if user.role in ["admin", "teacher"]:
        students = db.query(Student).all()
    elif user.role == "student":
        students = db.query(Student).filter(Student.email == user.email).all()
    else:
        raise HTTPException(status_code=403, detail="Access denied")

    return [
        {
            "id": s.id,
            "name": s.name,
            "roll_number": s.roll_number,
            "email": s.email,
            "semester": s.semester,
            "department": s.department
        }
        for s in students
    ]


@app.get("/api/students/{student_id}")
def get_student(
    student_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    student = db.query(Student).filter(
        Student.id == student_id
    ).first()

    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    if user.role == "student" and student.email != user.email:
        raise HTTPException(status_code=403, detail="You can only access your own records")

    if user.role not in ["student", "teacher", "admin"]:
        raise HTTPException(status_code=403, detail="Access denied")

    results = []

    for assessment in student.assessments:
        subject = db.query(Subject).filter(
            Subject.id == assessment.subject_id
        ).first()

        results.append({
            "subject": subject.name,
            "marks": assessment.marks_obtained,
            "total": assessment.total_marks,
            "percentage": round(
                assessment.marks_obtained / assessment.total_marks * 100, 2
            )
        })

    return {
        "id": student.id,
        "name": student.name,
        "roll_number": student.roll_number,
        "semester": student.semester,
        "department": student.department,
        "results": results
    }


@app.get("/api/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db)):
    total_students = db.query(Student).count()
    total_subjects = db.query(Subject).count()
    total_assessments = db.query(Assessment).count()

    average_marks = db.query(
        func.avg(
            Assessment.marks_obtained * 100.0 /
            Assessment.total_marks
        )
    ).scalar() or 0

    return {
        "total_students": total_students,
        "total_subjects": total_subjects,
        "total_assessments": total_assessments,
        "average_performance": round(average_marks, 2)
    }


@app.get("/api/subjects")
def get_subjects(db: Session = Depends(get_db)):
    subjects = db.query(Subject).all()

    return [
        {"id": s.id, "name": s.name, "code": s.code}
        for s in subjects
    ]


class AssessmentInput(BaseModel):
    student_id: int
    subject_id: int
    exam_name: str
    marks_obtained: float = Field(ge=0)
    total_marks: float = Field(gt=0)


class AttendanceInput(BaseModel):
    student_id: int
    subject_id: int
    total_classes: int = Field(gt=0)
    attended_classes: int = Field(ge=0)


@app.post("/api/assessments")
def add_assessment(data: AssessmentInput, db: Session = Depends(get_db)):
    if data.marks_obtained > data.total_marks:
        raise HTTPException(status_code=400, detail="Marks exceed total marks")

    if not db.query(Student).filter(Student.id == data.student_id).first():
        raise HTTPException(status_code=404, detail="Student not found")

    if not db.query(Subject).filter(Subject.id == data.subject_id).first():
        raise HTTPException(status_code=404, detail="Subject not found")

    record = Assessment(**data.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)

    return {"message": "Assessment added", "assessment_id": record.id}


@app.post("/api/attendance")
def add_attendance(data: AttendanceInput, db: Session = Depends(get_db)):
    if data.attended_classes > data.total_classes:
        raise HTTPException(
            status_code=400,
            detail="Attended classes cannot exceed total classes"
        )

    if not db.query(Student).filter(Student.id == data.student_id).first():
        raise HTTPException(status_code=404, detail="Student not found")

    if not db.query(Subject).filter(Subject.id == data.subject_id).first():
        raise HTTPException(status_code=404, detail="Subject not found")

    record = Attendance(**data.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)

    return {"message": "Attendance added", "attendance_id": record.id}


print("FastAPI application created successfully!")
print("Available API routes:", len(app.routes))

import networkx as nx
from collections import defaultdict

RULES = [
    {
        "id": "R1",
        "name": "Weak Subject Detection",
        "conditions": ["marks_below_50"],
        "conclusion": "weak_subject",
        "message": "Marks are below 50%. This subject needs immediate attention."
    },
    {
        "id": "R2",
        "name": "Improvement Required",
        "conditions": ["marks_50_to_69"],
        "conclusion": "needs_improvement",
        "message": "Performance is between 50% and 69%. More practice is recommended."
    },
    {
        "id": "R3",
        "name": "Attendance Risk",
        "conditions": ["attendance_below_75"],
        "conclusion": "attendance_risk",
        "message": "Attendance is below 75%. Attend more classes."
    },
    {
        "id": "R4",
        "name": "Strong Subject Detection",
        "conditions": ["marks_at_least_85"],
        "conclusion": "strong_subject",
        "message": "Performance is strong. Maintain consistency."
    },
    {
        "id": "R5",
        "name": "High Academic Risk",
        "conditions": ["weak_subject", "attendance_risk"],
        "conclusion": "academic_risk",
        "message": "Weak marks and low attendance indicate high academic risk."
    },
    {
        "id": "R6",
        "name": "Practice Recommendation",
        "conditions": ["weak_subject"],
        "conclusion": "practice_recommended",
        "message": "Follow a topic-wise practice plan for this subject."
    }
]


def forward_chaining(initial_facts):
    facts = set(initial_facts)
    trace = []
    changed = True

    while changed:
        changed = False

        for rule in RULES:
            conditions_met = all(
                condition in facts
                for condition in rule["conditions"]
            )

            already_derived = rule["conclusion"] in facts

            trace.append({
                "rule_id": rule["id"],
                "rule_name": rule["name"],
                "conditions": rule["conditions"],
                "conditions_met": conditions_met,
                "fired": conditions_met and not already_derived,
                "conclusion": rule["conclusion"],
                "explanation": rule["message"]
            })

            if conditions_met and not already_derived:
                facts.add(rule["conclusion"])
                changed = True

    return facts, trace


def backward_chaining(goal, facts, visited=None):
    if visited is None:
        visited = set()

    if goal in facts:
        return True, [f"Fact '{goal}' is already available."]

    if goal in visited:
        return False, [f"Cycle detected while checking '{goal}'."]

    visited.add(goal)

    relevant_rules = [
        rule for rule in RULES
        if rule["conclusion"] == goal
    ]

    if not relevant_rules:
        return False, [f"No rule found to prove '{goal}'."]

    explanation = []

    for rule in relevant_rules:
        explanation.append(
            f"Checking {rule['id']}: {rule['name']}"
        )

        all_proved = True

        for condition in rule["conditions"]:
            proved, sub_explanation = backward_chaining(
                condition, facts, visited.copy()
            )
            explanation.extend(sub_explanation)

            if not proved:
                all_proved = False

        if all_proved:
            explanation.append(
                f"Goal '{goal}' proved using {rule['id']}."
            )
            return True, explanation

    explanation.append(f"Goal '{goal}' could not be proved.")
    return False, explanation


print("Symbolic AI rule engine created!")
print("Total rules:", len(RULES))

def analyze_student(student_id, db):
    student = db.query(Student).filter(
        Student.id == student_id
    ).first()

    if not student:
        raise ValueError("Student not found")

    subject_results = []

    for assessment in student.assessments:
        subject = db.query(Subject).filter(
            Subject.id == assessment.subject_id
        ).first()

        percentage = (
            assessment.marks_obtained /
            assessment.total_marks
        ) * 100

        attendance_records = db.query(Attendance).filter(
            Attendance.student_id == student_id,
            Attendance.subject_id == assessment.subject_id
        ).all()

        total_classes = sum(
            record.total_classes for record in attendance_records
        )
        attended_classes = sum(
            record.attended_classes for record in attendance_records
        )

        attendance_percentage = (
            attended_classes / total_classes * 100
            if total_classes else 0
        )

        initial_facts = set()

        if percentage < 50:
            initial_facts.add("marks_below_50")
        elif percentage < 70:
            initial_facts.add("marks_50_to_69")

        if percentage >= 85:
            initial_facts.add("marks_at_least_85")

        if attendance_percentage < 75:
            initial_facts.add("attendance_below_75")

        facts, trace = forward_chaining(initial_facts)

        goal_proved, goal_trace = backward_chaining(
            "academic_risk", facts
        )

        recommendations = []

        if "weak_subject" in facts:
            recommendations.append(
                "Revise fundamental concepts and solve at least 10 practice questions daily."
            )

        if "needs_improvement" in facts:
            recommendations.append(
                "Practice previous year questions and revise difficult concepts."
            )

        if "attendance_risk" in facts:
            recommendations.append(
                "Improve attendance by attending upcoming classes regularly."
            )

        if "strong_subject" in facts:
            recommendations.append(
                "Maintain performance and attempt advanced-level problems."
            )

        if not recommendations:
            recommendations.append(
                "Continue regular revision and monitor your performance."
            )

        subject_results.append({
            "subject": subject.name,
            "marks_percentage": round(percentage, 2),
            "attendance_percentage": round(attendance_percentage, 2),
            "facts": sorted(facts),
            "academic_risk": goal_proved,
            "recommendations": recommendations,
            "reasoning_trace": trace,
            "backward_chaining_trace": goal_trace
        })

    return {
        "student_id": student.id,
        "student_name": student.name,
        "analysis": subject_results
    }


print("Database-connected Symbolic AI analyzer created!")

@app.post("/api/ai/analyze/{student_id}")
def ai_analyze(
    student_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    student = db.query(Student).filter(Student.id == student_id).first()

    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    if user.role == "student" and student.email != user.email:
        raise HTTPException(status_code=403, detail="You can only analyze your own performance")

    if user.role not in ["student", "teacher", "admin"]:
        raise HTTPException(status_code=403, detail="Access denied")

    try:
        return analyze_student(student_id, db)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@app.get("/api/ai/rules")
def get_ai_rules():
    return RULES


@app.post("/api/ai/backward-check/{student_id}")
def check_student_risk(
    student_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    student = db.query(Student).filter(
        Student.id == student_id
    ).first()

    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    if user.role == "student" and student.email != user.email:
        raise HTTPException(status_code=403, detail="You can only access your own analysis")

    if user.role not in ["student", "teacher", "admin"]:
        raise HTTPException(status_code=403, detail="Access denied")

    analysis = analyze_student(student_id, db)

    return {
        "student": student.name,
        "risk_analysis": [
            {
                "subject": item["subject"],
                "goal": "academic_risk",
                "proved": item["academic_risk"],
                "reasoning": item["backward_chaining_trace"]
            }
            for item in analysis["analysis"]
        ]
    }


@app.get("/api/ai/knowledge-graph")
def get_knowledge_graph():
    graph = nx.DiGraph()

    relationships = {
        "Programming": ["Python", "Java", "Data Structures"],
        "Data Structures": ["Arrays", "Linked Lists", "Trees", "Graphs"],
        "Machine Learning": ["Python", "Statistics", "Linear Algebra"],
        "Database Management": ["SQL", "Normalization", "ER Diagrams"],
        "Operating Systems": ["Processes", "Memory Management", "Scheduling"],
        "Computer Networks": ["OSI Model", "TCP/IP", "Routing"]
    }

    for subject, topics in relationships.items():
        graph.add_node(subject, node_type="subject")

        for topic in topics:
            graph.add_node(topic, node_type="topic")
            graph.add_edge(subject, topic)

    return {
        "nodes": [
            {"id": node, **data}
            for node, data in graph.nodes(data=True)
        ],
        "edges": [
            {"source": source, "target": target}
            for source, target in graph.edges()
        ]
    }


print("Symbolic AI APIs connected successfully!")

# Create login API


from pydantic import BaseModel, EmailStr
import hmac

class LoginInput(BaseModel):
    email: str
    password: str


def verify_password(password, stored):
    try:
        salt, original_hash = stored.split("$")

        new_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode(),
            salt.encode(),
            100000
        ).hex()

        return hmac.compare_digest(new_hash, original_hash)

    except Exception:
        return False


@app.post("/api/auth/login")
def login(data: LoginInput, db: Session = Depends(get_db)):

    user = db.query(User).filter(
        User.email == data.email
    ).first()

    if not user or not verify_password(
        data.password, user.password
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    student = db.query(Student).filter(
        Student.email == user.email
    ).first()

    return {
        "message": "Login successful",
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
            "student_id": student.id if student else None
        }
    }


print("Login API created successfully!")

# Create authentication system


from fastapi import Header
from datetime import datetime, timedelta
import secrets

@app.post("/api/auth/session-login")
def secure_login(
    data: LoginInput,
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(
        User.email == data.email
    ).first()

    if not user or not verify_password(data.password, user.password):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    token = secrets.token_urlsafe(32)

    ACTIVE_SESSIONS[token] = {
        "user_id": user.id,
        "expires_at": datetime.utcnow() + timedelta(hours=8)
    }

    student = db.query(Student).filter(
        Student.email == user.email
    ).first()

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
            "student_id": student.id if student else None
        }
    }


@app.get("/api/secure/me")
def secure_me(
    user: User = Depends(get_authenticated_user)
):
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role
    }


@app.get("/api/secure/students")
def secure_students(
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    if user.role in ["admin", "teacher"]:
        students = db.query(Student).all()

    else:
        students = db.query(Student).filter(
            Student.email == user.email
        ).all()

    return [
        {
            "id": s.id,
            "name": s.name,
            "roll_number": s.roll_number,
            "email": s.email,
            "semester": s.semester,
            "department": s.department
        }
        for s in students
    ]


@app.post("/api/secure/assessments")
def secure_add_assessment(
    data: AssessmentInput,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    if user.role not in ["teacher", "admin"]:
        raise HTTPException(
            status_code=403,
            detail="Only teachers and admins can add marks"
        )

    if data.marks_obtained > data.total_marks:
        raise HTTPException(status_code=400, detail="Invalid marks")

    if not db.query(Student).filter(
        Student.id == data.student_id
    ).first():
        raise HTTPException(status_code=404, detail="Student not found")

    if not db.query(Subject).filter(
        Subject.id == data.subject_id
    ).first():
        raise HTTPException(status_code=404, detail="Subject not found")

    record = Assessment(**data.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)

    return {
        "message": "Assessment added successfully",
        "assessment_id": record.id
    }


@app.post("/api/secure/attendance")
def secure_add_attendance(
    data: AttendanceInput,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    if user.role not in ["teacher", "admin"]:
        raise HTTPException(
            status_code=403,
            detail="Only teachers and admins can add attendance"
        )

    if data.attended_classes > data.total_classes:
        raise HTTPException(status_code=400, detail="Invalid attendance")

    record = Attendance(**data.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)

    return {
        "message": "Attendance added successfully",
        "attendance_id": record.id
    }


@app.post("/api/auth/logout")
def secure_logout(
    authorization: str = Header(None)
):
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1]
        ACTIVE_SESSIONS.pop(token, None)

    return {"message": "Logged out successfully"}


print("Secure authentication and role permissions created!")

# Create Assignment API


class AssignmentInput(BaseModel):
    student_id: int
    subject_id: int
    title: str
    marks_obtained: float = Field(ge=0)
    total_marks: float = Field(gt=0)
    status: str = "Submitted"


@app.post("/api/secure/assignments")
def add_assignment(
    data: AssignmentInput,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    if user.role not in ["teacher", "admin"]:
        raise HTTPException(
            status_code=403,
            detail="Only teachers and admins can add assignments"
        )

    if data.marks_obtained > data.total_marks:
        raise HTTPException(
            status_code=400,
            detail="Marks cannot exceed total marks"
        )

    student = db.query(Student).filter(
        Student.id == data.student_id
    ).first()

    subject = db.query(Subject).filter(
        Subject.id == data.subject_id
    ).first()

    if not student or not subject:
        raise HTTPException(
            status_code=404,
            detail="Student or subject not found"
        )

    record = Assignment(**data.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)

    return {
        "message": "Assignment saved successfully",
        "assignment_id": record.id
    }


@app.get("/api/secure/assignments")
def get_assignments(
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    query = db.query(Assignment)

    if user.role == "student":
        student = db.query(Student).filter(
            Student.email == user.email
        ).first()

        if not student:
            return []

        query = query.filter(
            Assignment.student_id == student.id
        )

    records = query.all()

    return [
        {
            "id": a.id,
            "student_id": a.student_id,
            "subject_id": a.subject_id,
            "title": a.title,
            "marks_obtained": a.marks_obtained,
            "total_marks": a.total_marks,
            "status": a.status
        }
        for a in records
    ]


print("Assignment APIs created successfully!")

# Create AI study Plan


from datetime import date, timedelta

def generate_study_plan(student_id, db):

    analysis_data = analyze_student(student_id, db)

    subjects = analysis_data["analysis"]

    priorities = []

    for item in subjects:
        marks = item["marks_percentage"]
        attendance = item["attendance_percentage"]

        if marks < 50:
            priority = "High"
            hours = 2
        elif marks < 70 or attendance < 75:
            priority = "Medium"
            hours = 1.5
        else:
            priority = "Low"
            hours = 1

        priorities.append({
            "subject": item["subject"],
            "marks": marks,
            "attendance": attendance,
            "priority": priority,
            "daily_hours": hours,
            "recommendations": item["recommendations"]
        })

    priorities.sort(
        key=lambda x: (
            {"High": 0, "Medium": 1, "Low": 2}[x["priority"]],
            x["marks"]
        )
    )

    activities = {
        "High": [
            "Revise fundamental concepts",
            "Practice solved examples",
            "Solve 10 topic-wise questions",
            "Attempt a short topic test",
            "Review mistakes and revise",
            "Practice previous year questions",
            "Take a weekly assessment"
        ],
        "Medium": [
            "Revise important concepts",
            "Practice numerical questions",
            "Study difficult topics",
            "Solve previous year questions",
            "Review class notes",
            "Attempt a practice test",
            "Revise weak areas"
        ],
        "Low": [
            "Quick concept revision",
            "Practice advanced questions",
            "Read reference material",
            "Solve application-based problems",
            "Revise important formulas",
            "Attempt a short quiz",
            "Maintain current performance"
        ]
    }

    study_schedule = []

    for day in range(7):

        day_tasks = []

        for subject in priorities:
            activity = activities[subject["priority"]][day]

            day_tasks.append({
                "subject": subject["subject"],
                "activity": activity,
                "hours": subject["daily_hours"],
                "priority": subject["priority"]
            })

        study_schedule.append({
            "day": (date.today() + timedelta(days=day)).strftime("%A"),
            "date": str(date.today() + timedelta(days=day)),
            "tasks": day_tasks
        })

    return {
        "student": analysis_data["student_name"],
        "plan_duration": "7 Days",
        "priority_analysis": priorities,
        "weekly_schedule": study_schedule,
        "daily_attendance_goal": "Attend all scheduled classes",
        "note": "Rule-based personalized study plan generated from academic records."
    }


print("AI Study Planner created successfully!")

# Connect with API


@app.get("/api/secure/study-plan/{student_id}")
def get_study_plan(
    student_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):

    student = db.query(Student).filter(
        Student.id == student_id
    ).first()

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Student not found"
        )

    if user.role == "student" and student.email != user.email:
        raise HTTPException(
            status_code=403,
            detail="You can only access your own study plan"
        )

    if user.role not in ["student", "teacher", "admin"]:
        raise HTTPException(status_code=403, detail="Access denied")

    return generate_study_plan(student_id, db)


print("Study Planner API connected successfully!")


@app.on_event("startup")
def initialize_demo_data():
    from . import seed



FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend"))


class StudentRegistrationInput(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=120)
    roll_number: str = Field(min_length=2, max_length=30)
    semester: int = Field(ge=1, le=12)
    department: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=8, max_length=128)


def hash_password(password):
    salt = secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        100000
    ).hex()
    return salt + "$" + hashed


@app.post("/api/auth/register/student")
def register_student(
    data: StudentRegistrationInput,
    db: Session = Depends(get_db)
):
    email = data.email.strip().lower()
    roll_number = data.roll_number.strip()

    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email already registered")

    if db.query(Student).filter(Student.roll_number == roll_number).first():
        raise HTTPException(status_code=409, detail="Roll number already registered")

    if db.query(Student).filter(Student.email == email).first():
        raise HTTPException(status_code=409, detail="Student email already registered")

    try:
        new_user = User(
            name=data.name.strip(),
            email=email,
            password=hash_password(data.password),
            role="student"
        )

        db.add(new_user)

        new_student = Student(
            name=data.name.strip(),
            email=email,
            roll_number=roll_number,
            semester=data.semester,
            department=data.department.strip()
        )

        db.add(new_student)
        db.commit()

        return {
            "message": "Student registration successful. You can now sign in."
        }

    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Registration failed")


class TeacherRegistrationInput(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=120)
    institution: str = Field(min_length=2, max_length=150)
    department: str = Field(min_length=2, max_length=100)
    designation: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=8, max_length=128)


@app.post("/api/auth/register/teacher")
def register_teacher(
    data: TeacherRegistrationInput,
    db: Session = Depends(get_db)
):
    email = data.email.strip().lower()

    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email already registered")

    if db.query(TeacherApplication).filter(
        TeacherApplication.email == email
    ).first():
        raise HTTPException(status_code=409, detail="Application already submitted")

    application = TeacherApplication(
        name=data.name.strip(),
        email=email,
        password=hash_password(data.password),
        institution=data.institution.strip(),
        department=data.department.strip(),
        designation=data.designation.strip(),
        status="pending"
    )

    try:
        db.add(application)
        db.commit()

        return {
            "message": "Teacher application submitted. Wait for admin approval."
        }

    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Application submission failed")


@app.get("/api/admin/teacher-applications")
def get_teacher_applications(
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")

    applications = db.query(TeacherApplication).filter(
        TeacherApplication.status == "pending"
    ).order_by(TeacherApplication.created_at.desc()).all()

    return [
        {
            "id": a.id,
            "name": a.name,
            "email": a.email,
            "institution": a.institution,
            "department": a.department,
            "designation": a.designation,
            "status": a.status,
            "created_at": a.created_at.isoformat() if a.created_at else None
        }
        for a in applications
    ]


@app.post("/api/admin/teacher-applications/{application_id}/approve")
def approve_teacher_application(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")

    application = db.query(TeacherApplication).filter(
        TeacherApplication.id == application_id
    ).first()

    if not application:
        raise HTTPException(status_code=404, detail="Application not found")

    if application.status != "pending":
        raise HTTPException(status_code=400, detail="Application is not pending")

    if db.query(User).filter(User.email == application.email).first():
        raise HTTPException(status_code=409, detail="User already exists")

    try:
        new_user = User(
            name=application.name,
            email=application.email,
            password=application.password,
            role="teacher"
        )

        db.add(new_user)
        application.status = "approved"
        application.password = ""
        db.commit()

        return {"message": "Teacher approved successfully"}

    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Approval failed")


@app.post("/api/admin/teacher-applications/{application_id}/reject")
def reject_teacher_application(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")

    application = db.query(TeacherApplication).filter(
        TeacherApplication.id == application_id
    ).first()

    if not application:
        raise HTTPException(status_code=404, detail="Application not found")

    if application.status != "pending":
        raise HTTPException(status_code=400, detail="Application is not pending")

    try:
        application.status = "rejected"
        application.password = ""
        db.commit()

        return {"message": "Teacher application rejected"}

    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Rejection failed")


from .statistical_engine import calculate_statistics, train_performance_model, predict_performance


def validate_analytics_access(student_id, user, db):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if user.role == "student" and student.email != user.email:
        raise HTTPException(status_code=403, detail="You can only access your own academic analytics")
    if user.role not in ["student", "teacher", "admin"]:
        raise HTTPException(status_code=403, detail="Access denied")
    return student


@app.get("/api/statistics/student/{student_id}")
def student_statistics(
    student_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    student = validate_analytics_access(student_id, user, db)
    return calculate_statistics(student, db, Assessment, Attendance, Subject)


@app.post("/api/ml/train")
def train_student_performance_model(
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    if user.role not in ["teacher", "admin"]:
        raise HTTPException(status_code=403, detail="Only teachers and admins can train the model")
    return train_performance_model(db, Student, Assessment, Attendance)


@app.get("/api/ml/model-status")
def student_model_status(user: User = Depends(get_authenticated_user)):
    from .statistical_engine import model_metadata
    return {
        "trained": model_metadata is not None,
        "model": model_metadata,
        "note": "The model is stored in application memory and must be retrained after a server restart."
    }


@app.post("/api/ml/predict/{student_id}/{subject_id}")
def predict_student_performance(
    student_id: int,
    subject_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    student = validate_analytics_access(student_id, user, db)
    if not db.query(Subject).filter(Subject.id == subject_id).first():
        raise HTTPException(status_code=404, detail="Subject not found")
    result = predict_performance(student, subject_id, db, Assessment, Attendance)
    if result.get("available"):
        history_record = PredictionHistory(
            student_id=student.id,
            subject_id=subject_id,
            predicted_percentage=result["predicted_percentage"]
        )
        db.add(history_record)
        db.commit()
        db.refresh(history_record)
        result["prediction_id"] = history_record.id
        result["predicted_at"] = history_record.created_at.isoformat()
    return result


@app.get("/api/ml/prediction-history/{student_id}")
def get_prediction_history(
    student_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user)
):
    validate_analytics_access(student_id, user, db)
    records = db.query(PredictionHistory).filter(
        PredictionHistory.student_id == student_id
    ).order_by(PredictionHistory.created_at.desc(), PredictionHistory.id.desc()).limit(50).all()

    results = []
    for record in records:
        subject = db.query(Subject).filter(Subject.id == record.subject_id).first()
        results.append({
            "id": record.id,
            "subject_id": record.subject_id,
            "subject": subject.name if subject else f"Subject {record.subject_id}",
            "predicted_percentage": record.predicted_percentage,
            "created_at": record.created_at.isoformat()
        })
    return results


FRONTEND_RELEASE = "statistical-ai-2026-12-07"

app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


