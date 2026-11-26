import os
from urllib.parse import urlparse
from dotenv import load_dotenv
import pg8000.native
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

load_dotenv()

app = FastAPI(title="LifeReady 2026 API")

# Helper to connect to Postgres using DATABASE_URL from .env
def get_db():
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        raise RuntimeError("DATABASE_URL not set in .env")
    url = urlparse(db_url)
    use_ssl = True if url.hostname and "neon.tech" in url.hostname else False

    return pg8000.native.Connection(
        user=url.username,
        password=url.password,
        host=url.hostname,
        port=url.port or 5432,
        database=url.path.lstrip("/"),
        ssl_context=use_ssl
    )

# Pydantic schema for form data validation
class RegistrationSchema(BaseModel):
    full_name: str
    email: str
    year_status: str
    workshop_id: int

# Get live workshop seat counts (Max 50 - current count)
@app.get("/api/workshops")
def get_workshops():
    conn = get_db()
    # Left join counts how many students are in each workshop
    query = """
        SELECT w.id, w.title, w.schedule_time, w.max_seats,
               COUNT(r.id) AS registered_count
        FROM workshops w
        LEFT JOIN registrations r ON w.id = r.workshop_track
        GROUP BY w.id, w.title, w.schedule_time, w.max_seats
        ORDER BY w.id;
    """
    rows = conn.run(query)
    conn.close()

    result = []
    for row in rows:
        w_id, title, time_slot, max_seats, reg_count = row
        remaining = max_seats - reg_count
        result.append({
            "id": w_id,
            "title": title,
            "schedule_time": time_slot,
            "max_seats": max_seats,
            "registered_count": reg_count,
            "remaining_seats": max(remaining, 0)
        })
    return result


# Register a student
@app.post("/api/register")
def register_student(data: RegistrationSchema):
    conn = get_db()
    
    # check if workshop is full
    seat_check = conn.run(
        "SELECT COUNT(*) FROM registrations WHERE workshop_track = :w_id;",
        w_id=data.workshop_id
    )
    current_count = seat_check[0][0]
    if current_count >= 50:
        conn.close()
        raise HTTPException(status_code=400, detail="Sorry, this workshop is already full!")

    # attempt insert
    try:
        conn.run(
            """
            INSERT INTO registrations (student_name, email_address, grade_level, workshop_track)
            VALUES (:name, :email, :grade, :track);
            """,
            name=data.full_name,
            email=data.email,
            grade=data.year_status,
            track=data.workshop_id
        )
        conn.close()
        return {"message": f"Seat reserved successfully for {data.full_name}!"}
    except pg8000.exceptions.DatabaseError as e:
        conn.close()
        error_msg = str(e)
        # catch the UNIQUE constraint error we tested earlier
        if "unique" in error_msg.lower() or "duplicate" in error_msg.lower():
            raise HTTPException(status_code=400, detail="This email is already registered.")
        raise HTTPException(status_code=500, detail="Database error occurred.")


# Get all registrations 
@app.get("/api/registrations")
def get_registrations(search: str = ""):
    conn = get_db()
    if search:
        query = """
            SELECT r.id, r.student_name, r.email_address, r.grade_level, 
                   w.title, r.submitted_at
            FROM registrations r
            JOIN workshops w ON r.workshop_track = w.id
            WHERE r.student_name ILIKE :term OR r.email_address ILIKE :term
            ORDER BY r.id DESC;
        """
        rows = conn.run(query, term=f"%{search}%")
    else:
        query = """
            SELECT r.id, r.student_name, r.email_address, r.grade_level, 
                   w.title, r.submitted_at
            FROM registrations r
            JOIN workshops w ON r.workshop_track = w.id
            ORDER BY r.id DESC;
        """
        rows = conn.run(query)
    conn.close()

    return [
        {
            "id": r[0],
            "name": r[1],
            "email": r[2],
            "grade": r[3],
            "workshop": r[4],
            "submitted_at": r[5].strftime("%Y-%m-%d %H:%M") if r[5] else ""
        }
        for r in rows
    ]


# Delete registration by ID (for Admin Dashboard)
@app.delete("/api/registrations/{reg_id}")
def delete_registration(reg_id: int):
    conn = get_db()
    conn.run("DELETE FROM registrations WHERE id = :id;", id=reg_id)
    conn.close()
    return {"message": "Registration deleted successfully."}


# Mount static folder at root so style.css, script.js, and admin.html work directly
app.mount("/", StaticFiles(directory="static", html=True), name="static")