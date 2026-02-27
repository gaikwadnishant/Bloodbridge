from flask import Blueprint, request, send_from_directory
import os
import smtplib
from email.message import EmailMessage
import logging
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from . import db
from .models import User, Donor, ContactMessage, Admin
from datetime import datetime, timezone
from collections import defaultdict
import os

try:
    from twilio.rest import Client as TwilioClient  # type: ignore
except Exception:  # twilio not installed or import error
    TwilioClient = None  # type: ignore

# Web Push support
try:
    from pywebpush import webpush, WebPushException  # type: ignore
except Exception:
    webpush = None  # type: ignore
    WebPushException = Exception  # type: ignore

bp = Blueprint('api', __name__)

# In-memory stores (ephemeral) for live locations and notifications
# NOTE: Replace with persistent storage or realtime service in production
donor_live_locations: dict[int, dict] = {}
donor_notifications: dict[int, list] = defaultdict(list)
donor_push_subscriptions: dict[int, list] = defaultdict(list)
seeker_notifications: dict[int, list] = defaultdict(list)


@bp.post('/auth/register')
def register():
    data = request.get_json(silent=True) or request.form
    name = data.get('name')
    email = data.get('email')
    contact = data.get('contact')
    username = data.get('username')
    password = data.get('password')

    if not all([name, email, username, password]):
        return {"error": "Missing required fields"}, 400

    if User.query.filter((User.username == username) | (User.email == email)).first():
        return {"error": "Username or email already exists"}, 409

    user = User(
        name=name,
        email=email,
        contact=contact,
        username=username,
        password_hash=generate_password_hash(password)
    )
    db.session.add(user)
    db.session.commit()
    return {"message": "Registered successfully", "userId": user.id}


@bp.post('/auth/login')
def login():
    data = request.get_json(silent=True) or request.form
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return {"error": "Missing credentials"}, 400

    user = User.query.filter_by(username=username).first()
    if not user or not check_password_hash(user.password_hash, password):
        return {"error": "Invalid username or password"}, 401

    return {"message": "Login successful", "user": {"id": user.id, "name": user.name}}


@bp.post('/admin/login')
def admin_login():
    data = request.get_json(silent=True) or request.form
    email = data.get('email')
    password = data.get('password')

    if not email or not password:
        return {"error": "Missing credentials"}, 400

    admin = Admin.query.filter_by(email=email).first()
    if not admin or not check_password_hash(admin.password_hash, password):
        return {"error": "Invalid email or password"}, 401

    return {"message": "Admin login successful", "admin": {"id": admin.id, "name": admin.name, "email": admin.email}}


UPLOAD_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'uploads'))
ALLOWED_IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg'}
MAX_IMAGE_BYTES = 10 * 1024 * 1024


@bp.post('/donors')
def create_donor():
    data = request.form or request.get_json(silent=True) or {}

    # Validate and store document
    document_path = None
    if 'document-upload' in request.files:
        f = request.files['document-upload']
        if not f or f.filename == '':
            return {"error": "ID document is required"}, 400
        filename = secure_filename(f.filename)
        ext = os.path.splitext(filename)[1].lower()
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            return {"error": "Only PNG/JPG images are allowed"}, 400
        f.stream.seek(0, os.SEEK_END)
        size = f.stream.tell()
        f.stream.seek(0)
        if size > MAX_IMAGE_BYTES:
            return {"error": "File too large. Max 10 MB"}, 400
        os.makedirs(UPLOAD_DIR, exist_ok=True)
        # Create unique filename
        base = os.path.splitext(filename)[0]
        safe_base = base[:40]
        save_name = f"{safe_base}_{User.query.count()+Donor.query.count()+1}{ext}"
        save_path = os.path.join(UPLOAD_DIR, save_name)
        f.save(save_path)
        document_path = save_name
    else:
        return {"error": "ID document is required"}, 400

    donor = Donor(
        full_name=data.get('full-name') or data.get('full_name') or '',
        email=data.get('email') or '',
        phone=data.get('phone') or '',
        dob=data.get('dob'),
        age=(int(data.get('age')) if data.get('age') else None),
        blood_type=data.get('blood-type') or data.get('blood_type') or '',
        gender=data.get('gender'),
        state=data.get('state') or '',
        district=data.get('district'),
        city=data.get('city'),
        status='pending',
        document_path=document_path
    )
    if not donor.full_name or not donor.email or not donor.phone or not donor.blood_type or not donor.state:
        return {"error": "Missing required donor fields"}, 400

    db.session.add(donor)
    db.session.commit()
    return {"message": "Donor saved", "donorId": donor.id}


@bp.get('/uploads/<path:filename>')
def serve_upload(filename: str):
    # NOTE: basic static serving. In production, protect/authorize as needed.
    return send_from_directory(UPLOAD_DIR, filename)


@bp.get('/admin/donors')
def admin_list_donors():
    status = request.args.get('status')
    query = Donor.query
    if status in {'pending', 'verified', 'rejected'}:
        query = query.filter(Donor.status == status)
    donors = query.order_by(Donor.created_at.desc()).all()
    return {
        "results": [
            {
                "id": d.id,
                "full_name": d.full_name,
                "email": d.email,
                "phone": d.phone,
                "blood_type": d.blood_type,
                "state": d.state,
                "district": d.district,
                "city": d.city,
                "status": d.status,
                "document_url": (f"/api/uploads/{d.document_path}" if d.document_path else None),
                "created_at": d.created_at.isoformat()
            } for d in donors
        ]
    }


@bp.get('/admin/donors/<int:donor_id>')
def admin_get_donor(donor_id: int):
    d = Donor.query.get_or_404(donor_id)
    return {
        "id": d.id,
        "full_name": d.full_name,
        "email": d.email,
        "phone": d.phone,
        "dob": d.dob,
        "age": d.age,
        "blood_type": d.blood_type,
        "gender": d.gender,
        "state": d.state,
        "district": d.district,
        "city": d.city,
        "status": d.status,
        "document_url": (f"/api/uploads/{d.document_path}" if d.document_path else None),
        "created_at": d.created_at.isoformat()
    }


@bp.post('/admin/donors/<int:donor_id>/verify')
def admin_verify_donor(donor_id: int):
    d = Donor.query.get_or_404(donor_id)
    d.status = 'verified'
    db.session.commit()
    return {"message": "Donor verified"}


@bp.post('/admin/donors/<int:donor_id>/reject')
def admin_reject_donor(donor_id: int):
    d = Donor.query.get_or_404(donor_id)
    d.status = 'rejected'
    db.session.commit()
    return {"message": "Donor rejected"}


@bp.get('/donors/search')
def search_donors():
    blood = request.args.get('blood_group') or request.args.get('blood') or request.args.get('blood-type')
    state = request.args.get('state')
    district = request.args.get('district')
    city = request.args.get('city')

    query = Donor.query
    if blood:
        query = query.filter(Donor.blood_type == blood)
    if state:
        query = query.filter(Donor.state == state)
    if district:
        query = query.filter(Donor.district == district)
    if city:
        query = query.filter(Donor.city == city)

    donors = query.order_by(Donor.created_at.desc()).limit(50).all()
    return {
        "results": [
            {
                "id": d.id,
                "name": d.full_name,
                "blood": d.blood_type,
                "state": d.state,
                "district": d.district,
                "city": d.city,
                "phone": d.phone,
                "email": d.email,
                # Always expose location as available if DEFAULT_LAT/LNG set
                "has_live_location": (
                    (d.id in donor_live_locations)
                    or (getattr(d, 'last_lat', None) is not None and getattr(d, 'last_lng', None) is not None)
                    or (os.environ.get('DEFAULT_LAT') and os.environ.get('DEFAULT_LNG'))
                )
            } for d in donors
        ]
    }


@bp.get('/donors/lookup')
def lookup_donor():
    """Lookup donor by phone or email for pre-registered users to link profile."""
    phone = (request.args.get('phone') or '').strip()
    email = (request.args.get('email') or '').strip()
    if not phone and not email:
        return {"error": "phone or email is required"}, 400

    query = Donor.query
    if phone:
        query = query.filter(Donor.phone == phone)
    if email:
        query = query.filter(Donor.email == email)
    donor = query.order_by(Donor.created_at.desc()).first()
    if not donor:
        return {"error": "Donor not found"}, 404
    return {
        "id": donor.id,
        "full_name": donor.full_name,
        "email": donor.email,
        "phone": donor.phone,
        "blood_type": donor.blood_type,
        "state": donor.state,
        "district": donor.district,
        "city": donor.city,
        "status": donor.status,
    }


@bp.post('/users/<int:user_id>/create-donor-profile')
def create_donor_profile_for_user(user_id: int):
    data = request.get_json(silent=True) or request.form
    
    # Check if user exists
    user = User.query.get_or_404(user_id)
    
    # Check if user already has a donor profile
    if user.donor_id:
        return {"error": "User already has a donor profile"}, 400
    
    # Create donor profile
    donor = Donor(
        full_name=data.get('full_name', user.name),
        email=data.get('email', user.email),
        phone=data.get('phone', user.contact or ''),
        blood_type=data.get('blood_type', ''),
        state=data.get('state', ''),
        district=data.get('district', ''),
        city=data.get('city', ''),
        status='pending'
    )
    
    db.session.add(donor)
    db.session.flush()  # Get the donor ID
    
    # Link user to donor profile
    user.donor_id = donor.id
    db.session.commit()
    
    return {"message": "Donor profile created successfully", "donor": {
        "id": donor.id,
        "full_name": donor.full_name,
        "email": donor.email,
        "phone": donor.phone,
        "blood_type": donor.blood_type,
        "state": donor.state,
        "district": donor.district,
        "city": donor.city,
        "status": donor.status
    }}


@bp.get('/users/<int:user_id>/donor-profile')
def get_user_donor_profile(user_id: int):
    user = User.query.get_or_404(user_id)
    
    if not user.donor_id:
        return {"error": "User does not have a donor profile"}, 404
    
    donor = Donor.query.get(user.donor_id)
    if not donor:
        return {"error": "Donor profile not found"}, 404
    
    return {
        "id": donor.id,
        "full_name": donor.full_name,
        "email": donor.email,
        "phone": donor.phone,
        "dob": donor.dob,
        "age": donor.age,
        "blood_type": donor.blood_type,
        "gender": donor.gender,
        "state": donor.state,
        "district": donor.district,
        "city": donor.city,
        "status": donor.status,
        "created_at": donor.created_at.isoformat()
    }


# ---- Live Location Endpoints ----

@bp.post('/donors/<int:donor_id>/location')
def update_donor_location(donor_id: int):
    Donor.query.get_or_404(donor_id)
    data = request.get_json(silent=True) or request.form
    try:
        lat = float(data.get('lat'))
        lng = float(data.get('lng'))
    except (TypeError, ValueError):
        return {"error": "lat and lng are required as numbers"}, 400
    accuracy = None
    try:
        if data.get('accuracy') is not None:
            accuracy = float(data.get('accuracy'))
    except (TypeError, ValueError):
        accuracy = None
    donor_live_locations[donor_id] = {
        "lat": lat,
        "lng": lng,
        "accuracy": accuracy,
        "updated_at": datetime.now(timezone.utc).isoformat()
    }
    # Persist fallback in DB
    d = Donor.query.get(donor_id)
    if d:
        d.last_lat = lat
        d.last_lng = lng
        d.last_loc_updated_at = datetime.utcnow()
        db.session.commit()
    return {"message": "Location updated"}


@bp.get('/donors/<int:donor_id>/location')
def get_donor_location(donor_id: int):
    Donor.query.get_or_404(donor_id)
    loc = donor_live_locations.get(donor_id)
    if loc:
        return {"available": True, "location": loc}
    # Fallback to last persisted location
    d = Donor.query.get(donor_id)
    if d and d.last_lat is not None and d.last_lng is not None:
        return {"available": True, "location": {
            "lat": d.last_lat,
            "lng": d.last_lng,
            "accuracy": None,
            "updated_at": (d.last_loc_updated_at.isoformat() if d.last_loc_updated_at else None)
        }}
    # Default fallback for all donors if configured
    try:
        default_lat = os.environ.get('DEFAULT_LAT')
        default_lng = os.environ.get('DEFAULT_LNG')
        if default_lat and default_lng:
            return {"available": True, "location": {
                "lat": float(default_lat),
                "lng": float(default_lng),
                "accuracy": None,
                "updated_at": None
            }}
    except Exception:
        pass
    return {"available": False}, 404


@bp.get('/config/default-location')
def get_default_location():
    try:
        default_lat = os.environ.get('DEFAULT_LAT')
        default_lng = os.environ.get('DEFAULT_LNG')
        if default_lat and default_lng:
            return {"lat": float(default_lat), "lng": float(default_lng)}
    except Exception:
        pass
    # Sensible fallback (Pune city center) if not configured
    return {"lat": 18.5204, "lng": 73.8567}


# ---- Donor Notification Endpoints ----

@bp.post('/donors/<int:donor_id>/notify')
def notify_donor(donor_id: int):
    donor = Donor.query.get_or_404(donor_id)
    data = request.get_json(silent=True) or request.form
    requester_name = (data.get('requester_name') or '').strip()
    requester_phone = (data.get('requester_phone') or '').strip()
    blood_group = (data.get('blood_group') or '').strip()
    message = (data.get('message') or 'Requester needs blood').strip()
    try:
        requester_user_id = int(data.get('requester_user_id')) if data.get('requester_user_id') is not None else None
    except Exception:
        requester_user_id = None

    if not requester_name:
        return {"error": "requester_name is required"}, 400

    payload = {
        "requested_at": datetime.now(timezone.utc).isoformat(),
        "donor_id": donor.id,
        "donor_name": donor.full_name,
        "requester_name": requester_name,
        "requester_phone": requester_phone or None,
        "blood_group": blood_group,
        "message": message,
    }
    donor_notifications[donor_id].append(payload)

    # Record seeker-side request history if the requester is a logged-in user
    if requester_user_id:
        seeker_entry = {
            "requested_at": payload["requested_at"],
            "donor_id": donor.id,
            "donor_name": donor.full_name,
            "blood_group": blood_group,
            "message": message,
        }
        seeker_notifications[requester_user_id].append(seeker_entry)

    # Attempt SMS via Twilio if configured
    try:
        account_sid = os.environ.get('TWILIO_ACCOUNT_SID')
        auth_token = os.environ.get('TWILIO_AUTH_TOKEN')
        from_number = os.environ.get('TWILIO_FROM_NUMBER')
        if TwilioClient and account_sid and auth_token and from_number and donor.phone:
            client = TwilioClient(account_sid, auth_token)
            sms_body = f"BloodBridge: {payload['requester_name']} requests {payload['blood_group'] or 'blood'}. Msg: {payload['message']}"
            client.messages.create(
                to=donor.phone,
                from_=from_number,
                body=sms_body[:1590]  # SMS length safety
            )
    except Exception:
        # Silent fail to keep API robust
        pass

    # Web Push to subscribed devices
    try:
        vapid_public = os.environ.get('VAPID_PUBLIC_KEY')
        vapid_private = os.environ.get('VAPID_PRIVATE_KEY')
        if webpush and vapid_public and vapid_private and donor_push_subscriptions.get(donor_id):
            for sub in list(donor_push_subscriptions.get(donor_id, [])):
                try:
                    webpush(
                        subscription_info=sub,
                        data=(
                            f"{payload['requester_name']} needs {payload['blood_group'] or 'blood'}. "
                            f"{payload['message']}"
                        ),
                        vapid_private_key=vapid_private,
                        vapid_claims={"sub": "mailto:admin@bloodbridge.com"}
                    )
                except Exception:
                    # If a push fails (expired), drop the subscription
                    try:
                        donor_push_subscriptions[donor_id].remove(sub)
                    except ValueError:
                        pass
    except Exception:
        pass

    # Email notification via SMTP (no VAPID/Twilio needed)
    try:
        smtp_host = os.environ.get('SMTP_HOST')
        smtp_port = int(os.environ.get('SMTP_PORT', '587'))
        smtp_user = os.environ.get('SMTP_USER')
        smtp_pass = os.environ.get('SMTP_PASS')
        smtp_from = os.environ.get('SMTP_FROM') or smtp_user
        if smtp_host and smtp_user and smtp_pass and smtp_from and donor.email:
            msg = EmailMessage()
            msg['Subject'] = f"BloodBridge: Blood request ({payload['blood_group'] or 'blood'})"
            msg['From'] = smtp_from
            msg['To'] = donor.email
            body_lines = [
                f"Dear {donor.full_name},",
                "",
                f"{payload['requester_name']} requested {payload['blood_group'] or 'blood'}.",
                f"Message: {payload['message']}",
                "",
                "Please respond if available.",
                "- BloodBridge"
            ]
            msg.set_content("\n".join(body_lines))

            # Choose SSL vs STARTTLS based on port
            if smtp_port == 465:
                with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15) as server:
                    server.login(smtp_user, smtp_pass)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
                    server.ehlo()
                    try:
                        server.starttls()
                        server.ehlo()
                    except Exception:
                        # Some servers may not need STARTTLS
                        pass
                    server.login(smtp_user, smtp_pass)
                    server.send_message(msg)
    except Exception as e:
        if os.environ.get('SMTP_DEBUG') == '1':
            logging.exception('SMTP send failed: %s', e)

    return {"message": "Notification queued", "notification": payload}


@bp.get('/push/vapid-public-key')
def get_vapid_public_key():
    key = os.environ.get('VAPID_PUBLIC_KEY')
    if not key:
        return {"error": "Web push not configured"}, 404
    return {"publicKey": key}


@bp.post('/donors/<int:donor_id>/push-subscribe')
def subscribe_push(donor_id: int):
    Donor.query.get_or_404(donor_id)
    sub = request.get_json(silent=True)
    if not sub or 'endpoint' not in sub:
        return {"error": "Invalid subscription"}, 400
    # Avoid duplicates by endpoint
    existing = donor_push_subscriptions.get(donor_id, [])
    if not any(s.get('endpoint') == sub.get('endpoint') for s in existing):
        donor_push_subscriptions[donor_id].append(sub)
    return {"message": "Subscribed"}


@bp.post('/donors/<int:donor_id>/push-unsubscribe')
def unsubscribe_push(donor_id: int):
    Donor.query.get_or_404(donor_id)
    sub = request.get_json(silent=True)
    if not sub or 'endpoint' not in sub:
        return {"error": "Invalid subscription"}, 400
    existing = donor_push_subscriptions.get(donor_id, [])
    donor_push_subscriptions[donor_id] = [s for s in existing if s.get('endpoint') != sub.get('endpoint')]
    return {"message": "Unsubscribed"}


@bp.get('/donors/<int:donor_id>/notifications')
def get_donor_notifications(donor_id: int):
    Donor.query.get_or_404(donor_id)
    return {"results": donor_notifications.get(donor_id, [])}


@bp.post('/donors/<int:donor_id>/notifications/clear')
def clear_donor_notifications(donor_id: int):
    Donor.query.get_or_404(donor_id)
    donor_notifications[donor_id] = []
    return {"message": "Cleared"}


@bp.get('/users/<int:user_id>/requests')
def get_user_requests(user_id: int):
    # Returns requests sent by this user via Notify Donor
    return {"results": seeker_notifications.get(user_id, [])}


@bp.post('/contact')
def contact_submit():
    data = request.get_json(silent=True) or request.form
    msg = ContactMessage(
        first_name=data.get('firstName') or data.get('first_name') or '',
        last_name=data.get('lastName') or data.get('last_name') or '',
        email=data.get('email') or '',
        phone=data.get('phone') or '',
        subject=data.get('subject') or '',
        message=data.get('message') or ''
    )

    if not all([msg.first_name, msg.last_name, msg.email, msg.phone, msg.subject, msg.message]):
        return {"error": "All fields are required"}, 400

    db.session.add(msg)
    db.session.commit()
    return {"message": "Message received"}
