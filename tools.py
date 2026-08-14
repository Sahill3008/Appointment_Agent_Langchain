# tools.py
import os
import requests
from langchain_core.tools import tool
from config import JAVA_API_BASE_URL

JAVA_API = JAVA_API_BASE_URL

# Symptom → Department mapping
# AI uses this to route patients to the right department
SYMPTOM_MAP = {
    # Cardiac
    "chest pain": "Cardiology",
    "heart pain": "Cardiology",
    "palpitations": "Cardiology",
    "shortness of breath": "Cardiology",
    "high blood pressure": "Cardiology",
    "bp": "Cardiology",
    # Ortho
    "joint pain": "Orthopedics",
    "back pain": "Orthopedics",
    "knee pain": "Orthopedics",
    "bone pain": "Orthopedics",
    "fracture": "Orthopedics",
    "shoulder pain": "Orthopedics",
    # Skin
    "rash": "Dermatology",
    "acne": "Dermatology",
    "skin": "Dermatology",
    "hair loss": "Dermatology",
    "itching": "Dermatology",
    # ENT
    "ear pain": "ENT",
    "ear": "ENT",
    "throat": "ENT",
    "sore throat": "ENT",
    "sinus": "ENT",
    "nose": "ENT",
    "hearing": "ENT",
    # Neuro
    "headache": "Neurology",
    "migraine": "Neurology",
    "dizziness": "Neurology",
    "seizure": "Neurology",
    "memory": "Neurology",
    "numbness": "Neurology",
    # Eyes
    "eye": "Ophthalmology",
    "vision": "Ophthalmology",
    "blurred": "Ophthalmology",
    # Children
    "child": "Pediatrics",
    "baby": "Pediatrics",
    "infant": "Pediatrics",
    "vaccination": "Pediatrics",
    # Diabetes
    "diabetes": "Diabetology",
    "blood sugar": "Diabetology",
    "sugar": "Diabetology",
    # Gynecology
    "pregnancy": "Gynecology",
    "periods": "Gynecology",
    "gynec": "Gynecology",
    # General fallback
    "fever": "General OPD",
    "cold": "General OPD",
    "cough": "General OPD",
    "vomiting": "General OPD",
    "fatigue": "General OPD",
    "weakness": "General OPD",
}


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _map_symptoms_to_department(symptoms: str) -> str:
    symptoms_lower = symptoms.lower()
    for keyword, dept in SYMPTOM_MAP.items():
        if keyword in symptoms_lower:
            return dept
    return "General OPD"  # safe fallback


# ─────────────────────────────────────────────────────────
# PATIENT TOOLS
# ─────────────────────────────────────────────────────────

@tool
def recommend_department_and_doctors(symptoms: str) -> str:
    """
    Given patient symptoms in natural language, identify the right
    hospital department and fetch available doctors in that department.
    ALWAYS call this first when a patient describes symptoms or asks
    which doctor to see. Do not call get_available_slots before this.
    Returns department name, doctor list with specializations,
    experience, consultation fee, and available slot counts.
    """
    try:
        department = _map_symptoms_to_department(symptoms)

        # Fetch doctors in this department
        doc_res = requests.get(
            f"{JAVA_API}/api/doctors",
            params={"department": department},
            timeout=10
        )

        # Fetch available slots filtered by department
        slot_res = requests.get(
            f"{JAVA_API}/api/slots",
            params={"department": department, "page": 0, "size": 20},
            timeout=10
        )

        result = f"Based on your symptoms, I recommend the "
        result += f"**{department} Department**.\n\n"

        if doc_res.status_code == 200:
            doctors = doc_res.json()
            if isinstance(doctors, dict):
                doctors = doctors.get("content", doctors)

            if doctors:
                result += "Available doctors:\n\n"
                for doc in doctors[:4]:
                    name = doc.get("name", "Unknown")
                    spec = doc.get("specialization") or doc.get("jobTitle", "")
                    exp = doc.get("experienceYears") or doc.get("experience_years", "")
                    fee = doc.get("consultationFee") or doc.get("consultation_fee", "")
                    qual = doc.get("qualification") or doc.get("designation", "")
                    result += f"• Dr. {name}\n"
                    if spec:
                        result += f"  Specialization: {spec}\n"
                    if qual:
                        result += f"  Qualification: {qual}\n"
                    if exp:
                        result += f"  Experience: {exp} years\n"
                    if fee:
                        result += f"  Consultation Fee: ₹{fee}\n"
                    result += "\n"

        if slot_res.status_code == 200:
            slot_data = slot_res.json()
            slots = slot_data.get("content", slot_data) \
                if isinstance(slot_data, dict) else slot_data

            if slots:
                result += f"There are {len(slots)} available slots "
                result += f"in {department}.\n"
                result += "Would you like me to show the slots for a "
                result += "specific doctor or date?"
            else:
                result += f"No slots currently available in {department}. "
                result += "Try a different date?"

        return result

    except Exception as e:
        return f"Error fetching department info: {str(e)}"


@tool
def login_user(email: str, password: str) -> str:
    """
    Log in a patient or doctor with their email and password.
    Call this before any action that requires authentication
    such as booking or cancelling appointments.
    Returns LOGIN_SUCCESS:<token> on success or an error message.
    The token is everything after the LOGIN_SUCCESS: prefix.
    """
    try:
        res = requests.post(
            f"{JAVA_API}/api/auth/login",
            json={"email": email, "password": password},
            timeout=10
        )
        if res.status_code == 200:
            data = res.json()
            token = (
                data.get("token")
                or data.get("accessToken")
                or data.get("jwt")
            )
            if token:
                return f"LOGIN_SUCCESS:{token}"
            return "Login succeeded but no token in response."
        return f"Login failed ({res.status_code}). Please check credentials."
    except Exception as e:
        return f"Login error: {str(e)}"


@tool
def get_available_slots(
    department: str = "",
    date: str = "",
    doctor_name: str = ""
) -> str:
    """
    Fetch available consultation slots from the hospital.
    Use after recommend_department_and_doctors to show specific slots.
    Optionally filter by department, date (YYYY-MM-DD), or doctor name.
    Returns slot IDs, times, doctor names, and availability.
    """
    try:
        params = {"page": 0, "size": 10}
        if department:
            params["department"] = department
        if date:
            params["startDate"] = date
            params["endDate"] = date
        if doctor_name:
            params["doctorName"] = doctor_name

        res = requests.get(
            f"{JAVA_API}/api/slots",
            params=params,
            timeout=10
        )

        if res.status_code != 200:
            return f"Could not fetch slots: {res.status_code}"

        data = res.json()
        slots = data.get("content", data) \
            if isinstance(data, dict) else data

        if not slots:
            return "No available slots found. Try a different date or department."

        result = "Available consultation slots:\n\n"
        for s in slots[:8]:
            slot_id = s.get("id")
            provider = (
                s.get("providerName")
                or s.get("doctorName")
                or s.get("provider", {}).get("name", "Unknown Doctor")
            )
            dept = (
                s.get("department")
                or s.get("provider", {}).get("organization", "")
            )
            start = s.get("startTime", "")
            end = s.get("endTime", "")
            capacity = s.get("capacity", 1)
            booked = s.get("bookedCount", 0)
            available = capacity - booked

            result += f"• Slot ID: {slot_id}\n"
            result += f"  Doctor: Dr. {provider}"
            if dept:
                result += f" ({dept})"
            result += f"\n  Time: {start} → {end}\n"
            result += f"  Spots available: {available}/{capacity}\n\n"

        return result

    except Exception as e:
        return f"Error fetching slots: {str(e)}"


@tool
def book_appointment(slot_id: int, jwt_token: str) -> str:
    """
    Book a consultation slot for the authenticated patient.
    Requires a valid JWT token from login_user.
    Always confirm the slot ID and doctor details with the
    patient before calling this. This action cannot be undone easily.
    Returns booking confirmation with appointment ID and details.
    """
    try:
        res = requests.post(
            f"{JAVA_API}/api/appointments",
            json={"slotId": slot_id},
            headers=_headers(jwt_token),
            timeout=10
        )

        if res.status_code in (200, 201):
            data = res.json()
            appt_id = data.get("id")
            status = data.get("status", "CONFIRMED")
            slot = data.get("slot", {})
            start = slot.get("startTime", "")
            provider = (
                slot.get("providerName")
                or slot.get("doctorName")
                or slot.get("provider", {}).get("name", "your doctor")
            )
            dept = slot.get("provider", {}).get("organization", "")

            return (
                f"✅ Appointment Confirmed!\n"
                f"Appointment ID: {appt_id}\n"
                f"Doctor: Dr. {provider}"
                + (f" — {dept}" if dept else "") +
                f"\nTime: {start}\n"
                f"Status: {status}\n"
                f"A confirmation email has been sent to you."
            )

        return f"Booking failed: {res.status_code} — {res.text}"

    except Exception as e:
        return f"Booking error: {str(e)}"


@tool
def get_my_appointments(jwt_token: str) -> str:
    """
    Fetch the patient's upcoming appointments.
    Use when patient asks 'what are my appointments',
    'show my bookings', or 'when is my next appointment'.
    Requires a valid JWT token from login_user.
    """
    try:
        res = requests.get(
            f"{JAVA_API}/api/appointments/upcoming",
            headers=_headers(jwt_token),
            timeout=10
        )

        if res.status_code != 200:
            return f"Could not fetch appointments: {res.status_code}"

        appointments = res.json()
        if not appointments:
            return "You have no upcoming appointments."

        result = "Your upcoming appointments:\n\n"
        for a in appointments:
            appt_id = a.get("id")
            status = a.get("status", "")
            slot = a.get("slot", {})
            start = slot.get("startTime", "")
            provider = (
                slot.get("providerName")
                or slot.get("provider", {}).get("name", "Unknown")
            )
            dept = slot.get("provider", {}).get("organization", "")

            result += f"• Appointment ID: {appt_id}\n"
            result += f"  Doctor: Dr. {provider}"
            if dept:
                result += f" ({dept})"
            result += f"\n  Time: {start}\n"
            result += f"  Status: {status}\n\n"

        return result

    except Exception as e:
        return f"Error: {str(e)}"


@tool
def cancel_appointment(appointment_id: int, jwt_token: str) -> str:
    """
    Cancel an existing appointment by its ID.
    Always ask the patient to confirm before cancelling.
    Cancellation triggers an email notification automatically.
    Requires a valid JWT token from login_user.
    """
    try:
        res = requests.delete(
            f"{JAVA_API}/api/appointments/{appointment_id}",
            headers=_headers(jwt_token),
            timeout=10
        )
        if res.status_code == 200:
            return (
                f"✅ Appointment {appointment_id} cancelled successfully. "
                f"A cancellation email has been sent."
            )
        return f"Cancellation failed: {res.status_code} — {res.text}"
    except Exception as e:
        return f"Error: {str(e)}"


# ─────────────────────────────────────────────────────────
# DOCTOR TOOLS
# ─────────────────────────────────────────────────────────

@tool
def get_todays_patients(jwt_token: str) -> str:
    """
    Get the list of patients booked with the doctor today.
    Use when doctor asks 'who are my patients today',
    'show today's schedule', or 'my appointments today'.
    Returns patient names, appointment times, and appointment IDs.
    """
    try:
        from datetime import date
        today = date.today().isoformat()

        res = requests.get(
            f"{JAVA_API}/api/appointments/upcoming",
            headers=_headers(jwt_token),
            timeout=10
        )

        if res.status_code != 200:
            return f"Could not fetch appointments: {res.status_code}"

        appointments = res.json()
        today_appointments = [
            a for a in appointments
            if a.get("slot", {}).get("startTime", "").startswith(today)
        ]

        if not today_appointments:
            return "No patients scheduled for today."

        result = f"Today's patients ({len(today_appointments)} appointments):\n\n"
        for i, a in enumerate(today_appointments, 1):
            appt_id = a.get("id")
            customer = a.get("customer", {})
            patient_name = customer.get("name", "Unknown Patient")
            start = a.get("slot", {}).get("startTime", "")
            status = a.get("status", "")

            result += f"{i}. {patient_name}\n"
            result += f"   Time: {start}\n"
            result += f"   Appointment ID: {appt_id}\n"
            result += f"   Status: {status}\n\n"

        return result

    except Exception as e:
        return f"Error: {str(e)}"


@tool
def get_upcoming_patients(jwt_token: str) -> str:
    """
    Get the doctor's upcoming appointments for the next 7 days.
    Use when doctor asks 'who do I have this week',
    'upcoming appointments', or 'weekly schedule'.
    """
    try:
        res = requests.get(
            f"{JAVA_API}/api/appointments/upcoming",
            headers=_headers(jwt_token),
            timeout=10
        )

        if res.status_code != 200:
            return f"Could not fetch appointments: {res.status_code}"

        appointments = res.json()
        if not appointments:
            return "No upcoming appointments."

        result = f"Upcoming appointments ({len(appointments)} total):\n\n"
        for a in appointments[:15]:
            appt_id = a.get("id")
            customer = a.get("customer", {})
            patient_name = customer.get("name", "Unknown Patient")
            start = a.get("slot", {}).get("startTime", "")
            status = a.get("status", "")

            result += f"• {patient_name}\n"
            result += f"  Time: {start}\n"
            result += f"  Appointment ID: {appt_id} | Status: {status}\n\n"

        return result

    except Exception as e:
        return f"Error: {str(e)}"


@tool
def mark_appointment_completed(
    appointment_id: int,
    jwt_token: str
) -> str:
    """
    Mark a specific appointment as completed after the consultation.
    Use when doctor says 'done', 'completed', 'next patient',
    or 'mark appointment X as done'.
    Requires the appointment ID and a valid JWT token.
    """
    try:
        res = requests.put(
            f"{JAVA_API}/api/appointments/{appointment_id}/complete",
            headers=_headers(jwt_token),
            timeout=10
        )
        if res.status_code == 200:
            return (
                f"✅ Appointment {appointment_id} marked as completed."
            )
        return f"Could not complete appointment: {res.status_code} — {res.text}"
    except Exception as e:
        return f"Error: {str(e)}"


@tool
def get_my_weekly_summary(jwt_token: str) -> str:
    """
    Get a summary of the doctor's appointments for the current week.
    Use when doctor asks 'how many patients this week',
    'weekly summary', or 'my stats'.
    Returns counts by status: booked, completed, cancelled.
    """
    try:
        res = requests.get(
            f"{JAVA_API}/api/appointments/my",
            headers=_headers(jwt_token),
            timeout=10
        )

        if res.status_code != 200:
            return f"Could not fetch summary: {res.status_code}"

        appointments = res.json()
        from datetime import date, timedelta
        week_start = date.today() - timedelta(days=date.today().weekday())
        week_end = week_start + timedelta(days=6)

        week_appointments = [
            a for a in appointments
            if week_start.isoformat()
            <= a.get("slot", {}).get("startTime", "")[:10]
            <= week_end.isoformat()
        ]

        confirmed = sum(
            1 for a in week_appointments
            if a.get("status") == "CONFIRMED"
        )
        completed = sum(
            1 for a in week_appointments
            if a.get("status") == "COMPLETED"
        )
        cancelled = sum(
            1 for a in week_appointments
            if a.get("status") == "CANCELLED"
        )

        return (
            f"Weekly Summary ({week_start} to {week_end}):\n\n"
            f"Total appointments: {len(week_appointments)}\n"
            f"✅ Confirmed/Upcoming: {confirmed}\n"
            f"✔️  Completed: {completed}\n"
            f"❌ Cancelled: {cancelled}\n"
        )

    except Exception as e:
        return f"Error: {str(e)}"


# ─────────────────────────────────────────────────────────
# TOOL SETS — imported by agent.py
# ─────────────────────────────────────────────────────────

PATIENT_TOOLS = [
    recommend_department_and_doctors,
    login_user,
    get_available_slots,
    book_appointment,
    get_my_appointments,
    cancel_appointment,
]

DOCTOR_TOOLS = [
    login_user,
    get_todays_patients,
    get_upcoming_patients,
    mark_appointment_completed,
    get_my_weekly_summary,
]
