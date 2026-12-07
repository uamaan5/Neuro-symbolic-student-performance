from sqlalchemy.orm import Session
from datetime import date, timedelta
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

if db.query(Student).count() > 0 and db.query(Subject).count() > 0:
    students = db.query(Student).order_by(Student.id).all()
    subjects = db.query(Subject).order_by(Subject.id).all()
    existing_keys = {
        (item.student_id, item.subject_id, item.exam_name)
        for item in db.query(Assessment).all()
    }
    attendance_keys = {
        (item.student_id, item.subject_id, item.attendance_date)
        for item in db.query(Attendance).all()
    }
    ability = {
        student.id: [58, 70, 82, 64, 76][index % 5]
        for index, student in enumerate(students)
    }
    subject_effect = {
        subject.id: [5, -4, 2, -2, 4][index % 5]
        for index, subject in enumerate(subjects)
    }

    for round_number in range(1, 7):
        exam_date = date.today() - timedelta(days=(7 - round_number) * 14)
        for student_index, student in enumerate(students):
            for subject_index, subject in enumerate(subjects):
                exam_name = f"Demo Practice {round_number}"
                key = (student.id, subject.id, exam_name)
                attendance_rate = 68 + ((student_index * 9 + subject_index * 5 + round_number * 3) % 30)
                if key not in existing_keys:
                    variation = ((student_index * 3 + subject_index * 2 + round_number) % 7) - 3
                    marks = max(35, min(98, ability[student.id] + subject_effect[subject.id] + round_number * 1.2 + variation))
                    db.add(Assessment(
                        student_id=student.id,
                        subject_id=subject.id,
                        exam_name=exam_name,
                        marks_obtained=round(marks, 1),
                        total_marks=100,
                        exam_date=exam_date
                    ))
                    existing_keys.add(key)

                attendance_date = exam_date - timedelta(days=2)
                attendance_key = (student.id, subject.id, attendance_date)
                if attendance_key not in attendance_keys:
                    total_classes = 30 + round_number * 2
                    attended_classes = round(total_classes * attendance_rate / 100)
                    db.add(Attendance(
                        student_id=student.id,
                        subject_id=subject.id,
                        total_classes=total_classes,
                        attended_classes=attended_classes,
                        attendance_date=attendance_date
                    ))
                    attendance_keys.add(attendance_key)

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

