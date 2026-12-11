import os
import re
from typing import Optional
from urllib.parse import urlparse
from dotenv import load_dotenv
import pg8000.native
import pg8000.exceptions
from fastapi import FastAPI, HTTPException, Header
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

load_dotenv()

app = FastAPI(title="LifeReady 2026 API")

ADMIN_PASS = os.getenv("ADMIN_PASS", "admin2026")
ALLOWED_GRADES = {"SHS", "Undergraduate", "Graduating", "Alumni"}
EMAIL_REGEX = re.compile(r"^[a-z0-9._%+-]+@atena\.edu\.ph$")


def get_db():
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        raise RuntimeError("DATABASE_URL not set")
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


def verify_admin(x_admin_pass: Optional[str]):
    if x_admin_pass != ADMIN_PASS:
        raise HTTPException(status_code=401, detail="Invalid admin passcode.")


class RegistrationSchema(BaseModel):
    full_name: str
    email: str
    year_status: str
    workshop_id: int


def validate_inputs(data: RegistrationSchema):
    clean_name = data.full_name.strip()
    clean_email = data.email.strip().lower()

    if len(clean_name) < 2 or len(clean_name) > 100:
        raise HTTPException(status_code=400, detail="Name must be 2 to 100 characters.")

    if len(clean_email) > 150 or not EMAIL_REGEX.match(clean_email):
        raise HTTPException(status_code=400, detail="Please use a valid @atena.edu.ph email.")

    if data.year_status not in ALLOWED_GRADES:
        raise HTTPException(status_code=400, detail="Invalid year level selected.")

    return clean_name, clean_email


# check admin passcode
@app.get("/api/admin/verify")
def check_passcode(x_admin_pass: Optional[str] = Header(default=None)):
    verify_admin(x_admin_pass)
    return {"ok": True}


# get workshops and live seat counts
@app.get("/api/workshops")
def get_workshops():
    conn = get_db()
    try:
        query = """
            SELECT w.id, w.title, w.schedule_time, w.max_seats,
                   COUNT(r.id) AS registered_count
            FROM workshops w
            LEFT JOIN registrations r ON w.id = r.workshop_track
            GROUP BY w.id, w.title, w.schedule_time, w.max_seats
            ORDER BY w.id;
        """
        rows = conn.run(query)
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
    finally:
        conn.close()


# register new student
@app.post("/api/register")
def register_student(data: RegistrationSchema):
    clean_name, clean_email = validate_inputs(data)
    conn = get_db()
    try:
        w_rows = conn.run(
            "SELECT max_seats FROM workshops WHERE id = :w_id;",
            w_id=data.workshop_id
        )
        if not w_rows:
            raise HTTPException(status_code=400, detail="Selected workshop does not exist.")

        max_seats = w_rows[0][0]
        seat_check = conn.run(
            "SELECT COUNT(*) FROM registrations WHERE workshop_track = :w_id;",
            w_id=data.workshop_id
        )
        if seat_check[0][0] >= max_seats:
            raise HTTPException(status_code=400, detail="Sorry, this workshop is already full.")

        try:
            conn.run(
                """
                INSERT INTO registrations (student_name, email_address, grade_level, workshop_track)
                VALUES (:name, :email, :grade, :track);
                """,
                name=clean_name,
                email=clean_email,
                grade=data.year_status,
                track=data.workshop_id
            )
            return {"message": f"Seat reserved for {clean_name}!"}
        except pg8000.exceptions.DatabaseError as e:
            err = str(e).lower()
            if "unique" in err or "duplicate" in err:
                raise HTTPException(status_code=400, detail="This email is already registered.")
            raise HTTPException(status_code=500, detail="Database error occurred.")
    finally:
        conn.close()


# list registrations with search and workshop filter
@app.get("/api/registrations")
def get_registrations(
    search: str = "",
    workshop_id: int = 0,
    x_admin_pass: Optional[str] = Header(default=None)
):
    verify_admin(x_admin_pass)
    conn = get_db()
    try:
        clean_search = search.strip()
        query = """
            SELECT r.id, r.student_name, r.email_address, r.grade_level,
                   r.workshop_track, w.title, r.submitted_at
            FROM registrations r
            JOIN workshops w ON r.workshop_track = w.id
            WHERE (:term = '' OR r.student_name ILIKE :like_term OR r.email_address ILIKE :like_term)
              AND (:w_id = 0 OR r.workshop_track = :w_id)
            ORDER BY r.id DESC;
        """
        rows = conn.run(
            query,
            term=clean_search,
            like_term=f"%{clean_search}%",
            w_id=workshop_id
        )
        return [
            {
                "id": r[0],
                "name": r[1],
                "email": r[2],
                "grade": r[3],
                "workshop_id": r[4],
                "workshop": r[5],
                "submitted_at": r[6].strftime("%Y-%m-%d %H:%M") if r[6] else ""
            }
            for r in rows
        ]
    finally:
        conn.close()


# edit existing registration
@app.put("/api/registrations/{reg_id}")
def update_registration(
    reg_id: int,
    data: RegistrationSchema,
    x_admin_pass: Optional[str] = Header(default=None)
):
    verify_admin(x_admin_pass)
    clean_name, clean_email = validate_inputs(data)
    conn = get_db()
    try:
        existing = conn.run("SELECT id FROM registrations WHERE id = :id;", id=reg_id)
        if not existing:
            raise HTTPException(status_code=404, detail="Registration not found.")

        w_rows = conn.run(
            "SELECT max_seats FROM workshops WHERE id = :w_id;",
            w_id=data.workshop_id
        )
        if not w_rows:
            raise HTTPException(status_code=400, detail="Selected workshop does not exist.")

        # exclude current user so editing name doesn't fail when room is full
        seat_check = conn.run(
            "SELECT COUNT(*) FROM registrations WHERE workshop_track = :w_id AND id != :id;",
            w_id=data.workshop_id,
            id=reg_id
        )
        if seat_check[0][0] >= w_rows[0][0]:
            raise HTTPException(status_code=400, detail="Target workshop is already full.")

        try:
            conn.run(
                """
                UPDATE registrations
                SET student_name = :name,
                    email_address = :email,
                    grade_level = :grade,
                    workshop_track = :track
                WHERE id = :id;
                """,
                name=clean_name,
                email=clean_email,
                grade=data.year_status,
                track=data.workshop_id,
                id=reg_id
            )
            return {"message": "Registration updated."}
        except pg8000.exceptions.DatabaseError as e:
            err = str(e).lower()
            if "unique" in err or "duplicate" in err:
                raise HTTPException(status_code=400, detail="Another registration already uses this email.")
            raise HTTPException(status_code=500, detail="Database error occurred.")
    finally:
        conn.close()


# delete registration
@app.delete("/api/registrations/{reg_id}")
def delete_registration(
    reg_id: int,
    x_admin_pass: Optional[str] = Header(default=None)
):
    verify_admin(x_admin_pass)
    conn = get_db()
    try:
        deleted = conn.run(
            "DELETE FROM registrations WHERE id = :id RETURNING id;",
            id=reg_id
        )
        if not deleted:
            raise HTTPException(status_code=404, detail="Registration not found.")
        return {"message": "Registration deleted."}
    finally:
        conn.close()


# serve static files
app.mount("/", StaticFiles(directory="static", html=True), name="static")
