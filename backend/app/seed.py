from sqlalchemy.orm import Session
from .database import SessionLocal, Base, engine
from .models import User, Student, Subject, Assessment, Attendance, Assignment
import hashlib, secrets

Base.metadata.create_all(bind=engine)
db = SessionLocal()

if db.query(Student).count() == 0:

    students = [
        Student(
            name="Aarav Sharma",
            roll_number="NS101",
            email="aarav@example.com",
            semester=5,
            department="CSE AI & ML"
        ),
        Student(
            name="Rahul Verma",
            roll_number="NS102",
            email="rahul@example.com",
            semester=5,
            department="CSE AI & ML"
        ),
        Student(
            name="Priya Singh",
            roll_number="NS103",
            email="priya@example.com",
            semester=5,
            department="CSE AI & ML"
        )
    ]

    subjects = [
        Subject(name="Data Structures", code="CS501"),
        Subject(name="Machine Learning", code="CS502"),
        Subject(name="Database Management", code="CS503"),
        Subject(name="Operating Systems", code="CS504"),
        Subject(name="Computer Networks", code="CS505")
    ]

    db.add_all(students)
    db.add_all(subjects)
    db.commit()

    db.refresh(students[0])
    db.refresh(students[1])
    db.refresh(students[2])

    for student in students:
        for index, subject in enumerate(subjects):
            marks = [
                [82, 45, 72, 58, 88],
                [65, 78, 55, 80, 70],
                [92, 88, 85, 90, 95]
            ]

            db.add(
                Assessment(
                    student_id=student.id,
                    subject_id=subject.id,
                    exam_name="Mid Semester",
                    marks_obtained=marks[students.index(student)][index],
                    total_marks=100
                )
            )

            db.add(
                Attendance(
                    student_id=student.id,
                    subject_id=subject.id,
                    total_classes=40,
                    attended_classes=[30, 34, 38][students.index(student)]
                )
            )

    db.commit()

print("Demo student data inserted successfully!")
print("Students:", db.query(Student).count())
print("Subjects:", db.query(Subject).count())
print("Assessments:", db.query(Assessment).count())
print("Attendance records:", db.query(Attendance).count())

db.close()

def hash_password(password):
    salt = secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000).hex()
    return salt + "$" + hashed

demo_users = [
    ("Aarav Sharma", "aarav@example.com", "student"),
    ("Rahul Verma", "rahul@example.com", "student"),
    ("Priya Singh", "priya@example.com", "student"),
    ("Demo Teacher", "teacher@demo.com", "teacher"),
    ("Demo Admin", "admin@demo.com", "admin")
]
db = SessionLocal()
for name, email, role in demo_users:
    if not db.query(User).filter(User.email == email).first():
        db.add(User(name=name, email=email, password=hash_password("demo123"), role=role))
db.commit()
db.close()

