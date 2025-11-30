import streamlit as st
import os
from dotenv import load_dotenv
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from datetime import datetime, timedelta
import requests
from twilio.rest import Client
import random
from groq import Groq
import json

load_dotenv()

st.set_page_config(
    page_title="MediCare Pro - AI Consultation Booking",
    page_icon="🏥",
    layout="wide"
)

if 'step' not in st.session_state:
    st.session_state.step = 'welcome'
if 'user_data' not in st.session_state:
    st.session_state.user_data = {}
if 'selected_service' not in st.session_state:
    st.session_state.selected_service = None
if 'appointments' not in st.session_state:
    st.session_state.appointments = []
if 'otp_verified' not in st.session_state:
    st.session_state.otp_verified = False

GOOGLE_CLIENT_ID = os.getenv('GOOGLE_CLIENT_ID')
GOOGLE_CLIENT_SECRET = os.getenv('GOOGLE_CLIENT_SECRET')
GOOGLE_REDIRECT_URI = 'http://localhost:8501'
GOOGLE_CALENDAR_ID = os.getenv('GOOGLE_CALENDAR_ID', 'primary')
TWILIO_SID = os.getenv('TWILIO_ACCOUNT_SID')
TWILIO_TOKEN = os.getenv('TWILIO_AUTH_TOKEN')
TWILIO_PHONE = os.getenv('TWILIO_PHONE_NUMBER')
GROQ_API_KEY = os.getenv('GROQ_API_KEY')
RAZORPAY_KEY = os.getenv('RAZORPAY_KEY_ID')
RAZORPAY_SECRET = os.getenv('RAZORPAY_KEY_SECRET')

try:
    twilio_client = Client(TWILIO_SID, TWILIO_TOKEN) if TWILIO_SID and TWILIO_TOKEN else None
    groq_client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None
except:
    twilio_client = None
    groq_client = None

SERVICES = [
    {
        "id": "general_consultation",
        "name": "General Consultation",
        "description": "Routine check-up with our general physicians",
        "duration": 30,
        "price": 500,
        "icon": "👨‍⚕️"
    },
    {
        "id": "specialist_consultation",
        "name": "Specialist Consultation",
        "description": "Expert consultation (Cardiology, Orthopedics, etc.)",
        "duration": 45,
        "price": 1200,
        "icon": "🩺"
    },
    {
        "id": "diagnostic_tests",
        "name": "Diagnostic Tests",
        "description": "Blood tests, X-rays, ECG, and diagnostics",
        "duration": 60,
        "price": 800,
        "icon": "🔬"
    },
    {
        "id": "vaccination",
        "name": "Vaccination Services",
        "description": "COVID-19, Flu, and other vaccinations",
        "duration": 15,
        "price": 300,
        "icon": "💉"
    },
    {
        "id": "physiotherapy",
        "name": "Physiotherapy Session",
        "description": "Physical therapy and rehabilitation",
        "duration": 45,
        "price": 700,
        "icon": "🤸"
    }
]

st.markdown("""
<style>
    .main {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 20px;
    }

    .stButton>button {
        width: 100%;
        background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%);
        color: white;
        font-weight: 600;
        border: none;
        padding: 12px;
        border-radius: 10px;
        font-size: 16px;
    }

    .service-card {
        background: white;
        border-radius: 15px;
        padding: 20px;
        margin: 10px 0;
        border-left: 5px solid #4facfe;
        box-shadow: 0 4px 6px rgba(0,0,0,0.1);
    }

    .appointment-card {
        background: #f8f9fa;
        border-radius: 12px;
        padding: 15px;
        margin: 10px 0;
        border: 2px solid #e5e7eb;
    }

    .success-box {
        background: #d1fae5;
        border-left: 4px solid #10b981;
        padding: 15px;
        border-radius: 8px;
        color: #065f46;
        margin: 10px 0;
    }

    .info-box {
        background: #dbeafe;
        border-left: 4px solid #3b82f6;
        padding: 15px;
        border-radius: 8px;
        color: #1e40af;
        margin: 10px 0;
    }

    .warning-box {
        background: #fef3c7;
        border-left: 4px solid #f59e0b;
        padding: 15px;
        border-radius: 8px;
        color: #92400e;
        margin: 10px 0;
    }
</style>
""", unsafe_allow_html=True)

def get_google_calendar_service():
    """Get Google Calendar service with OAuth2"""
    try:
        creds_json = {
            "token": os.getenv('GOOGLE_ACCESS_TOKEN'),
            "refresh_token": os.getenv('GOOGLE_REFRESH_TOKEN'),
            "token_uri": "https://oauth2.googleapis.com/token",
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "scopes": ["https://www.googleapis.com/auth/calendar"]
        }
        creds = Credentials.from_authorized_user_info(creds_json)
        return build('calendar', 'v3', credentials=creds)
    except Exception as e:
        st.error(f"Google Calendar authentication failed: {e}")
        return None

def send_otp(phone):
    """Send OTP via Twilio"""
    if not twilio_client:
        st.session_state.demo_otp = "123456"
        return True, "123456"

    try:
        otp = str(random.randint(100000, 999999))
        message = twilio_client.messages.create(
            body=f"Your MediCare Pro OTP is: {otp}. Valid for 5 minutes.",
            from_=TWILIO_PHONE,
            to=phone
        )
        st.session_state.otp = otp
        return True, otp
    except Exception as e:
        st.error(f"Failed to send OTP: {e}")
        return False, None

def get_available_slots(date_str, service_duration):
    """Fetch available time slots from Google Calendar"""
    service = get_google_calendar_service()
    if not service:
        return ["09:00", "10:00", "11:00", "14:00", "15:00", "16:00"]

    try:
        start_time = datetime.strptime(f"{date_str} 09:00", "%Y-%m-%d %H:%M")
        end_time = datetime.strptime(f"{date_str} 18:00", "%Y-%m-%d %H:%M")

        events_result = service.events().list(
            calendarId=GOOGLE_CALENDAR_ID,
            timeMin=start_time.isoformat() + 'Z',
            timeMax=end_time.isoformat() + 'Z',
            singleEvents=True,
            orderBy='startTime'
        ).execute()

        events = events_result.get('items', [])

        available_slots = []
        current = start_time

        while current < end_time:
            slot_end = current + timedelta(minutes=service_duration)

            is_free = True
            for event in events:
                event_start = datetime.fromisoformat(event['start'].get('dateTime', '').replace('Z', '+00:00'))
                event_end = datetime.fromisoformat(event['end'].get('dateTime', '').replace('Z', '+00:00'))

                if (current >= event_start and current < event_end) or                    (slot_end > event_start and slot_end <= event_end):
                    is_free = False
                    break

            if is_free and current + timedelta(minutes=service_duration) <= end_time:
                available_slots.append(current.strftime("%H:%M"))

            current += timedelta(minutes=30)

        return available_slots if available_slots else ["09:00", "10:00", "11:00"]

    except Exception as e:
        st.error(f"Error fetching slots: {e}")
        return ["09:00", "10:00", "11:00", "14:00", "15:00"]

def create_calendar_event(booking_data):
    """Create appointment in Google Calendar"""
    service = get_google_calendar_service()
    if not service:
        return f"DEMO-{random.randint(1000, 9999)}"

    try:
        start_datetime = f"{booking_data['date']}T{booking_data['time']}:00"
        end_datetime = (datetime.fromisoformat(start_datetime) + 
                       timedelta(minutes=booking_data['duration'])).isoformat()

        event = {
            'summary': f"MediCare - {booking_data['service_name']}",
            'description': f"Patient: {booking_data['name']}\nEmail: {booking_data['email']}\nPhone: {booking_data['phone']}",
            'start': {'dateTime': start_datetime, 'timeZone': 'Asia/Kolkata'},
            'end': {'dateTime': end_datetime, 'timeZone': 'Asia/Kolkata'},
            'attendees': [{'email': booking_data['email']}],
            'reminders': {
                'useDefault': False,
                'overrides': [
                    {'method': 'email', 'minutes': 24 * 60},
                    {'method': 'popup', 'minutes': 30},
                ],
            },
        }

        created_event = service.events().insert(
            calendarId=GOOGLE_CALENDAR_ID, 
            body=event, 
            sendUpdates='all'
        ).execute()

        return created_event['id']

    except Exception as e:
        st.error(f"Failed to create appointment: {e}")
        return None

def get_user_appointments(email):
    """Fetch user's upcoming appointments"""
    service = get_google_calendar_service()
    if not service:
        return [
            {
                'id': 'demo1',
                'summary': 'MediCare - General Consultation',
                'start': {'dateTime': (datetime.now() + timedelta(days=2)).isoformat()},
                'description': f'Patient: Demo User\nEmail: {email}'
            },
            {
                'id': 'demo2',
                'summary': 'MediCare - Specialist Consultation',
                'start': {'dateTime': (datetime.now() + timedelta(days=5)).isoformat()},
                'description': f'Patient: Demo User\nEmail: {email}'
            }
        ]

    try:
        now = datetime.utcnow().isoformat() + 'Z'
        events_result = service.events().list(
            calendarId=GOOGLE_CALENDAR_ID,
            timeMin=now,
            maxResults=20,
            singleEvents=True,
            orderBy='startTime',
            q=email
        ).execute()

        return events_result.get('items', [])

    except Exception as e:
        st.error(f"Failed to fetch appointments: {e}")
        return []

def update_appointment(event_id, new_date, new_time, duration):
    """Reschedule appointment"""
    service = get_google_calendar_service()
    if not service:
        return True 
    try:
        event = service.events().get(calendarId=GOOGLE_CALENDAR_ID, eventId=event_id).execute()

        new_start = f"{new_date}T{new_time}:00"
        new_end = (datetime.fromisoformat(new_start) + timedelta(minutes=duration)).isoformat()

        event['start']['dateTime'] = new_start
        event['end']['dateTime'] = new_end

        updated_event = service.events().update(
            calendarId=GOOGLE_CALENDAR_ID, 
            eventId=event_id, 
            body=event, 
            sendUpdates='all'
        ).execute()

        return True

    except Exception as e:
        st.error(f"Failed to reschedule: {e}")
        return False

def cancel_appointment(event_id):
    """Cancel appointment"""
    service = get_google_calendar_service()
    if not service:
        return True  

    try:
        service.events().delete(
            calendarId=GOOGLE_CALENDAR_ID, 
            eventId=event_id, 
            sendUpdates='all'
        ).execute()
        return True

    except Exception as e:
        st.error(f"Failed to cancel: {e}")
        return False

def create_payment_link(amount, customer_data, booking_id):
    """Create Razorpay payment link"""
    if not RAZORPAY_KEY or not RAZORPAY_SECRET:
        return f"https://demo-payment.com/pay/{booking_id}"

    try:
        import razorpay
        client = razorpay.Client(auth=(RAZORPAY_KEY, RAZORPAY_SECRET))

        payment_link = client.payment_link.create({
            "amount": amount * 100,
            "currency": "INR",
            "description": f"Medical Consultation - {customer_data['name']}",
            "customer": {
                "name": customer_data['name'],
                "email": customer_data['email'],
                "contact": customer_data['phone']
            },
            "notify": {"sms": True, "email": True},
            "reminder_enable": True,
            "callback_url": "https://yourdomain.com/payment-success",
            "callback_method": "get"
        })

        return payment_link['short_url']

    except Exception as e:
        st.error(f"Payment link creation failed: {e}")
        return None

def get_ai_health_recommendation(symptoms):
    """Get AI-powered health recommendations"""
    if not groq_client:
        return "AI service unavailable. Please consult a doctor for personalized advice."

    try:
        prompt = f"""As a medical AI assistant, provide a brief health recommendation based on these symptoms: {symptoms}

        Include:
        1. Possible conditions (disclaimer: not a diagnosis)
        2. Recommended specialist to consult
        3. Urgency level (Low/Medium/High)

        Keep response under 150 words and always advise consulting a doctor."""

        response = groq_client.chat.completions.create(
            messages=[
                {"role": "system", "content": "You are a helpful medical AI assistant. Always include disclaimers."},
                {"role": "user", "content": prompt}
            ],
            model="llama-3.3-70b-versatile",
            temperature=0.7,
            max_tokens=250
        )

        return response.choices[0].message.content

    except Exception as e:
        return f"AI recommendation unavailable: {e}"

st.title("🏥 MediCare Pro - AI Consultation Booking")
st.markdown("### Your AI-Powered Healthcare Assistant")

with st.sidebar:
    st.image("https://via.placeholder.com/200x100/4facfe/ffffff?text=MediCare+Pro", use_container_width=True)
    st.markdown("---")

    menu = st.radio(
        "Navigation",
        ["🏠 Home", "📅 Book Appointment", "📋 Manage Appointments", "🤖 AI Health Assistant"],
        index=0
    )

    st.markdown("---")
    st.markdown("### Quick Stats")
    st.metric("Total Services", len(SERVICES))
    st.metric("Available Today", "12 Slots")
    st.metric("AI Powered", "✓")

if menu == "🏠 Home":
    col1, col2 = st.columns([2, 1])

    with col1:
        st.markdown('<div class="info-box"><h3>Welcome to MediCare Pro!</h3><p>Book medical consultations with ease using our AI-powered booking system.</p></div>', unsafe_allow_html=True)

        st.markdown("### 🌟 Our Services")

        for service in SERVICES:
            with st.container():
                st.markdown(f"""
                <div class="service-card">
                    <h4>{service['icon']} {service['name']}</h4>
                    <p>{service['description']}</p>
                    <div style="display: flex; justify-content: space-between; margin-top: 10px;">
                        <span><strong>Duration:</strong> {service['duration']} mins</span>
                        <span><strong>Price:</strong> ₹{service['price']}</span>
                    </div>
                </div>
                """, unsafe_allow_html=True)

    with col2:
        st.markdown("### Why Choose Us?")
        st.success("✓ AI-Powered Recommendations")
        st.success("✓ Instant Booking Confirmation")
        st.success("✓ Secure Payment Gateway")
        st.success("✓ SMS & Email Notifications")
        st.success("✓ Easy Rescheduling")

        st.markdown("### Contact Us")
        st.info("📞 +91-9876543210\n📧 contact@medicarepro.com")

elif menu == "📅 Book Appointment":
    st.markdown("## Book Your Appointment")

    if 'booking_step' not in st.session_state:
        st.session_state.booking_step = 1

    if st.session_state.booking_step == 1:
        st.markdown("### Step 1: Select Service")

        service_names = [f"{s['icon']} {s['name']} - ₹{s['price']}" for s in SERVICES]
        selected_service_idx = st.selectbox("Choose a service:", range(len(service_names)), format_func=lambda x: service_names[x])

        selected_service = SERVICES[selected_service_idx]
        st.session_state.selected_service = selected_service

        st.markdown(f"""
        <div class="info-box">
            <h4>{selected_service['icon']} {selected_service['name']}</h4>
            <p>{selected_service['description']}</p>
            <p><strong>Duration:</strong> {selected_service['duration']} minutes | <strong>Price:</strong> ₹{selected_service['price']}</p>
        </div>
        """, unsafe_allow_html=True)

        if st.button("Continue →"):
            st.session_state.booking_step = 2
            st.rerun()

    elif st.session_state.booking_step == 2:
        st.markdown("### Step 2: Your Details")

        name = st.text_input("Full Name *", placeholder="John Doe")
        email = st.text_input("Email Address *", placeholder="john@example.com")
        phone = st.text_input("Phone Number *", placeholder="+91-9876543210")

        col1, col2 = st.columns(2)
        with col1:
            if st.button("← Back"):
                st.session_state.booking_step = 1
                st.rerun()

        with col2:
            if st.button("Send OTP →"):
                if name and email and phone:
                    st.session_state.user_data = {"name": name, "email": email, "phone": phone}
                    success, otp = send_otp(phone)
                    if success:
                        st.success(f"✅ OTP sent to {phone}")
                        if 'demo_otp' in st.session_state:
                            st.info(f"Demo Mode: Your OTP is {st.session_state.demo_otp}")
                        st.session_state.booking_step = 3
                        st.rerun()
                else:
                    st.error("Please fill all fields")

    elif st.session_state.booking_step == 3:
        st.markdown("### Step 3: Verify OTP")

        otp_input = st.text_input("Enter 6-digit OTP", max_chars=6)

        col1, col2 = st.columns(2)
        with col1:
            if st.button("← Back"):
                st.session_state.booking_step = 2
                st.rerun()

        with col2:
            if st.button("Verify OTP"):
                expected_otp = st.session_state.get('otp') or st.session_state.get('demo_otp')
                if otp_input == expected_otp:
                    st.success("✅ Phone verified successfully!")
                    st.session_state.otp_verified = True
                    st.session_state.booking_step = 4
                    st.rerun()
                else:
                    st.error("❌ Invalid OTP. Please try again.")

    elif st.session_state.booking_step == 4:
        st.markdown("### Step 4: Choose Date & Time")

        selected_date = st.date_input(
            "Preferred Date",
            min_value=datetime.now().date(),
            max_value=datetime.now().date() + timedelta(days=30)
        )

        date_str = selected_date.strftime("%Y-%m-%d")
        service_duration = st.session_state.selected_service['duration']

        available_slots = get_available_slots(date_str, service_duration)

        st.markdown("**Available Time Slots:**")
        selected_time = st.radio("Select a time slot:", available_slots, horizontal=True)

        col1, col2 = st.columns(2)
        with col1:
            if st.button("← Back"):
                st.session_state.booking_step = 3
                st.rerun()

        with col2:
            if st.button("Confirm Booking"):
                booking_data = {
                    **st.session_state.user_data,
                    'service_name': st.session_state.selected_service['name'],
                    'service_id': st.session_state.selected_service['id'],
                    'duration': service_duration,
                    'price': st.session_state.selected_service['price'],
                    'date': date_str,
                    'time': selected_time
                }

                event_id = create_calendar_event(booking_data)

                if event_id:
                    st.session_state.booking_id = event_id
                    st.session_state.booking_data = booking_data
                    st.session_state.booking_step = 5
                    st.rerun()

    elif st.session_state.booking_step == 5:
        st.markdown("### Step 5: Payment")

        booking_data = st.session_state.booking_data

        st.markdown(f"""
        <div class="success-box">
            <h3>✅ Appointment Confirmed!</h3>
            <p><strong>Service:</strong> {booking_data['service_name']}</p>
            <p><strong>Date:</strong> {booking_data['date']}</p>
            <p><strong>Time:</strong> {booking_data['time']}</p>
            <p><strong>Amount:</strong> ₹{booking_data['price']}</p>
        </div>
        """, unsafe_allow_html=True)

        payment_link = create_payment_link(
            booking_data['price'],
            st.session_state.user_data,
            st.session_state.booking_id
        )

        if payment_link:
            st.markdown(f"### 💳 Complete Payment")
            st.markdown(f"[Click here to pay ₹{booking_data['price']}]({payment_link})")
            st.info("📧 Payment link has been sent to your email and SMS")

        if st.button("Done"):
            st.session_state.booking_step = 1
            st.balloons()
            st.success("Thank you! Your appointment is confirmed. See you soon!")

elif menu == "📋 Manage Appointments":
    st.markdown("## Manage Your Appointments")

    email_input = st.text_input("Enter your email to view appointments:", placeholder="your@email.com")

    if st.button("Fetch My Appointments"):
        if email_input:
            appointments = get_user_appointments(email_input)

            if appointments:
                st.success(f"Found {len(appointments)} upcoming appointment(s)")

                for idx, apt in enumerate(appointments):
                    with st.expander(f"📅 {apt.get('summary', 'Appointment')} - {apt['start'].get('dateTime', '')[:10]}"):
                        start_dt = apt['start'].get('dateTime', '')
                        if start_dt:
                            apt_datetime = datetime.fromisoformat(start_dt.replace('Z', '+00:00'))

                            st.markdown(f"""
                            <div class="appointment-card">
                                <p><strong>Service:</strong> {apt.get('summary', 'N/A')}</p>
                                <p><strong>Date:</strong> {apt_datetime.strftime('%Y-%m-%d')}</p>
                                <p><strong>Time:</strong> {apt_datetime.strftime('%H:%M')}</p>
                                <p><strong>Status:</strong> Upcoming</p>
                            </div>
                            """, unsafe_allow_html=True)

                            col1, col2, col3 = st.columns(3)

                            with col1:
                                if st.button("📝 Reschedule", key=f"reschedule_{idx}"):
                                    st.session_state.reschedule_apt = apt
                                    st.session_state.show_reschedule = True

                            with col2:
                                if st.button("❌ Cancel", key=f"cancel_{idx}"):
                                    if cancel_appointment(apt['id']):
                                        st.success("✅ Appointment cancelled successfully!")
                                        st.rerun()

                            with col3:
                                st.markdown(f"[View Details](#)")

                            if st.session_state.get('show_reschedule') and st.session_state.get('reschedule_apt', {}).get('id') == apt['id']:
                                st.markdown("---")
                                st.markdown("### Reschedule Appointment")

                                new_date = st.date_input(
                                    "New Date",
                                    min_value=datetime.now().date(),
                                    key=f"new_date_{idx}"
                                )

                                new_slots = get_available_slots(new_date.strftime("%Y-%m-%d"), 30)
                                new_time = st.selectbox("New Time", new_slots, key=f"new_time_{idx}")

                                if st.button("Confirm Reschedule", key=f"confirm_reschedule_{idx}"):
                                    if update_appointment(apt['id'], new_date.strftime("%Y-%m-%d"), new_time, 30):
                                        st.success("✅ Appointment rescheduled successfully!")
                                        st.session_state.show_reschedule = False
                                        st.rerun()
            else:
                st.warning("No upcoming appointments found for this email.")
        else:
            st.error("Please enter your email address")

elif menu == "🤖 AI Health Assistant":
    st.markdown("## AI Health Recommendation")

    st.markdown('<div class="warning-box"><strong>Disclaimer:</strong> This is an AI assistant and not a substitute for professional medical advice. Always consult a qualified doctor.</div>', unsafe_allow_html=True)

    symptoms = st.text_area(
        "Describe your symptoms:",
        placeholder="E.g., I have been experiencing headaches and fever for 2 days...",
        height=150
    )

    if st.button("Get AI Recommendation"):
        if symptoms:
            with st.spinner("Analyzing symptoms with AI..."):
                recommendation = get_ai_health_recommendation(symptoms)

                st.markdown(f"""
                <div class="info-box">
                    <h4>🤖 AI Health Recommendation</h4>
                    <p>{recommendation}</p>
                </div>
                """, unsafe_allow_html=True)

                st.markdown("### Recommended Actions")
                col1, col2 = st.columns(2)

                with col1:
                    st.info("**Book a consultation**")
                    if st.button("Book Specialist Consultation"):
                        st.session_state.selected_service = SERVICES[1]  
                        st.session_state.booking_step = 2
                        st.rerun()

                with col2:
                    st.info("**Get diagnostic tests**")
                    if st.button("Book Diagnostic Tests"):
                        st.session_state.selected_service = SERVICES[2]  
                        st.session_state.booking_step = 2
                        st.rerun()
        else:
            st.error("Please describe your symptoms")

st.markdown("---")
st.markdown("""
<div style='text-align: center; color: white;'>
    <p>🏥 MediCare Pro - Powered by AI | 📞 Support: +91-9876543210 | 📧 support@medicarepro.com</p>
    <p>Made with ❤️ for Cliqtrix 2025</p>
</div>
""", unsafe_allow_html=True)