from collections import defaultdict
from statistics import mean, median, pstdev
from datetime import date

from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score

trained_model = None
model_metadata = None


def calculate_statistics(student, db, Assessment, Attendance, Subject):
    assessments = db.query(Assessment).filter(
        Assessment.student_id == student.id
    ).order_by(Assessment.exam_date, Assessment.id).all()

    if not assessments:
        return {
            "student_id": student.id,
            "student_name": student.name,
            "sample_size": 0,
            "message": "No assessment records available yet.",
            "overall": None,
            "subjects": [],
            "trend": []
        }

    percentages = [
        (item.marks_obtained / item.total_marks) * 100
        for item in assessments if item.total_marks
    ]

    subject_groups = defaultdict(list)
    trend = []

    for item in assessments:
        subject = db.query(Subject).filter(Subject.id == item.subject_id).first()
        if not item.total_marks:
            continue
        percentage = round(item.marks_obtained / item.total_marks * 100, 2)
        subject_name = subject.name if subject else f"Subject {item.subject_id}"
        subject_groups[item.subject_id].append(percentage)
        trend.append({
            "exam": item.exam_name or "Assessment",
            "subject": subject_name,
            "date": item.exam_date.isoformat() if item.exam_date else None,
            "percentage": percentage
        })

    attendance = db.query(Attendance).filter(
        Attendance.student_id == student.id
    ).all()
    total_classes = sum(item.total_classes for item in attendance)
    attended_classes = sum(item.attended_classes for item in attendance)
    attendance_rate = attended_classes / total_classes * 100 if total_classes else None

    subject_stats = []
    for subject_id, values in subject_groups.items():
        subject = db.query(Subject).filter(Subject.id == subject_id).first()
        subject_stats.append({
            "subject": subject.name if subject else f"Subject {subject_id}",
            "count": len(values),
            "mean": round(mean(values), 2),
            "median": round(median(values), 2),
            "standard_deviation": round(pstdev(values), 2) if len(values) > 1 else 0
        })

    overall_mean = mean(percentages)
    overall_std = pstdev(percentages) if len(percentages) > 1 else 0

    return {
        "student_id": student.id,
        "student_name": student.name,
        "sample_size": len(percentages),
        "overall": {
            "mean": round(overall_mean, 2),
            "median": round(median(percentages), 2),
            "standard_deviation": round(overall_std, 2),
            "minimum": round(min(percentages), 2),
            "maximum": round(max(percentages), 2),
            "attendance_percentage": round(attendance_rate, 2) if attendance_rate is not None else None
        },
        "subjects": subject_stats,
        "trend": trend,
        "note": "Statistics describe the records currently stored; they are not proof of causation."
    }


def _training_rows(db, Student, Assessment, Attendance):
    rows = []
    records = db.query(Assessment).order_by(Assessment.exam_date, Assessment.id).all()
    attendance_records = db.query(Attendance).all()
    prior_results = defaultdict(list)

    for record in records:
        if not record.total_marks:
            continue

        student = db.query(Student).filter(Student.id == record.student_id).first()
        if not student:
            continue

        relevant_attendance = [
            item for item in attendance_records
            if item.student_id == record.student_id
            and item.subject_id == record.subject_id
            and record.exam_date
            and item.attendance_date
            and item.attendance_date <= record.exam_date
        ]
        total_classes = sum(item.total_classes for item in relevant_attendance)
        attended_classes = sum(item.attended_classes for item in relevant_attendance)
        attendance_rate = attended_classes / total_classes * 100 if total_classes else 0

        previous_values = prior_results[record.student_id]
        previous_average = mean(previous_values) if previous_values else 0

        features = [
            float(attendance_rate),
            float(student.semester or 0),
            float(record.subject_id or 0),
            float(previous_average)
        ]
        target = (record.marks_obtained / record.total_marks) * 100
        rows.append((features, target))
        prior_results[record.student_id].append(target)

    return rows


def train_performance_model(db, Student, Assessment, Attendance):
    global trained_model, model_metadata

    rows = _training_rows(db, Student, Assessment, Attendance)
    if len(rows) < 10:
        return {
            "trained": False,
            "sample_count": len(rows),
            "required_samples": 10,
            "message": "At least 10 assessment records are required. Add more real student assessment data."
        }

    split_index = max(1, int(len(rows) * 0.8))
    split_index = min(split_index, len(rows) - 1)
    x_train = [row[0] for row in rows[:split_index]]
    y_train = [row[1] for row in rows[:split_index]]
    x_test = [row[0] for row in rows[split_index:]]
    y_test = [row[1] for row in rows[split_index:]]

    model = RandomForestRegressor(
        n_estimators=150,
        max_depth=5,
        min_samples_leaf=2,
        random_state=42
    )
    model.fit(x_train, y_train)
    predictions = model.predict(x_test)

    mae = mean_absolute_error(y_test, predictions)
    r2 = r2_score(y_test, predictions) if len(y_test) > 1 else None

    trained_model = model
    model_metadata = {
        "sample_count": len(rows),
        "mae": round(float(mae), 2),
        "r2": round(float(r2), 3) if r2 is not None else None,
        "trained_at": date.today().isoformat()
    }

    return {
        "trained": True,
        **model_metadata,
        "message": "Model trained in memory. Treat predictions as experimental until a larger, representative dataset is available."
    }


def predict_performance(student, subject_id, db, Assessment, Attendance):
    if trained_model is None:
        return {
            "available": False,
            "message": "Train the model first. Model training is not persisted across server restarts."
        }

    attendance_records = db.query(Attendance).filter(
        Attendance.student_id == student.id,
        Attendance.subject_id == subject_id
    ).all()
    total_classes = sum(item.total_classes for item in attendance_records)
    attended_classes = sum(item.attended_classes for item in attendance_records)
    attendance_rate = attended_classes / total_classes * 100 if total_classes else 0

    history = db.query(Assessment).filter(
        Assessment.student_id == student.id,
        Assessment.subject_id == subject_id
    ).all()
    other_records = db.query(Assessment).filter(
        Assessment.student_id == student.id
    ).all()
    previous_average = (
        mean([(item.marks_obtained / item.total_marks) * 100 for item in other_records if item.total_marks])
        if any(item.total_marks for item in other_records) else 0
    )

    features = [[
        float(attendance_rate),
        float(student.semester or 0),
        float(subject_id),
        float(previous_average)
    ]]
    prediction = float(trained_model.predict(features)[0])

    return {
        "available": True,
        "student": student.name,
        "subject_id": subject_id,
        "predicted_percentage": round(max(0, min(100, prediction)), 2),
        "historical_assessments": len(history),
        "model": model_metadata,
        "warning": "Experimental estimate, not a guaranteed result. Model performance depends on the quality and quantity of training data."
    }
