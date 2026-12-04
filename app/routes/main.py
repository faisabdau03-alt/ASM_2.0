import uuid
from datetime import datetime, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app, session, abort
from flask_login import current_user
from app.extensions import db
from app.models import Fleet, Service, Gallery, Testimonial, Booking, SiteSetting
from app.forms import BookingForm
from app.utils import generate_booking_code, format_date_id, normalize_whatsapp_number

main_bp = Blueprint('main', __name__)


@main_bp.app_context_processor
def inject_global_data():
    """Inject settings and helpers across all templates safely."""
    try:
        raw_wa = SiteSetting.get('whatsapp_number', current_app.config.get('WHATSAPP_NUMBER', '62882005363151'))
        settings_dict = {
            'company_name': SiteSetting.get('company_name', 'ASM Transport Kebumen'),
            'tagline': SiteSetting.get('tagline', 'Perjalanan Nyaman, Kenangan Berkesan'),
            'whatsapp_number': normalize_whatsapp_number(raw_wa),
            'office_phone': SiteSetting.get('office_phone', current_app.config.get('OFFICE_PHONE', '0882005363151')),
            'office_email': SiteSetting.get('office_email', 'info@asmtransport.id'),
            'address': SiteSetting.get('address', 'Jl. Raya Kebumen - Purworejo KM. 5, Kebumen, Jawa Tengah 54311'),
            'operating_hours': SiteSetting.get('operating_hours', 'Senin - Minggu: 24 Jam Pelayanan Reservasi'),
            'about_summary': SiteSetting.get('about_summary', 'ASM Transport (PO Alula Sadida Maryam) adalah penyedia jasa transportasi bus pariwisata terpercaya yang berbasis di Kebumen, Jawa Tengah.'),
            'instagram_url': SiteSetting.get('instagram_url', 'https://instagram.com/asmtransport_kebumen'),
            'facebook_url': SiteSetting.get('facebook_url', 'https://facebook.com'),
            'tiktok_url': SiteSetting.get('tiktok_url', 'https://tiktok.com'),
            'youtube_url': SiteSetting.get('youtube_url', 'https://youtube.com'),
        }
    except Exception:
        settings_dict = {
            'company_name': 'ASM Transport Kebumen',
            'tagline': 'Perjalanan Nyaman, Kenangan Berkesan',
            'whatsapp_number': '62882005363151',
            'office_phone': '0882005363151',
            'office_email': 'info@asmtransport.id',
            'address': 'Jl. Raya Kebumen - Purworejo KM. 5, Kebumen, Jawa Tengah 54311',
            'operating_hours': 'Senin - Minggu: 24 Jam Pelayanan Reservasi',
            'about_summary': 'ASM Transport (PO Alula Sadida Maryam) adalah penyedia jasa transportasi bus pariwisata terpercaya yang berbasis di Kebumen, Jawa Tengah.',
            'instagram_url': 'https://instagram.com/asmtransport_kebumen',
            'facebook_url': 'https://facebook.com',
            'tiktok_url': 'https://tiktok.com',
            'youtube_url': 'https://youtube.com',
        }
    return {
        'site_settings': settings_dict,
        'current_year': datetime.utcnow().year,
        'format_date_id': format_date_id
    }


@main_bp.route('/')
def index():
    """Homepage"""
    featured_fleets = Fleet.query.filter_by(is_active=True, is_featured=True).limit(4).all()
    if not featured_fleets:
        featured_fleets = Fleet.query.filter_by(is_active=True).limit(4).all()

    services = Service.query.filter_by(is_active=True).order_by(Service.display_order.asc()).limit(6).all()
    galleries = Gallery.query.filter_by(is_featured=True).limit(8).all()
    if not galleries:
        galleries = Gallery.query.order_by(Gallery.created_at.desc()).limit(8).all()

    testimonials = Testimonial.query.filter_by(is_active=True, is_featured=True).order_by(Testimonial.created_at.desc()).limit(6).all()
    fleets_count = Fleet.query.filter_by(is_active=True).count()
    completed_trips = Booking.query.filter_by(status='Selesai').count() + 150  # baseline demo count

    return render_template(
        'pages/index.html',
        featured_fleets=featured_fleets,
        services=services,
        galleries=galleries,
        testimonials=testimonials,
        fleets_count=fleets_count,
        completed_trips=completed_trips
    )


@main_bp.route('/profil')
def about():
    """Company Profile page"""
    testimonials = Testimonial.query.filter_by(is_active=True).limit(3).all()
    fleets_count = Fleet.query.filter_by(is_active=True).count()
    return render_template('pages/about.html', testimonials=testimonials, fleets_count=fleets_count)


@main_bp.route('/armada')
def fleets():
    """Fleet Catalog page with optional category filter"""
    category_filter = request.args.get('kategori', '').strip()
    query = Fleet.query.filter_by(is_active=True)

    if category_filter:
        query = query.filter_by(category=category_filter)

    fleet_list = query.order_by(Fleet.is_featured.desc(), Fleet.seat_capacity.desc()).all()
    categories = ['Big Bus', 'Medium Bus', 'Executive Bus', 'HiAce / Minibus']

    return render_template(
        'pages/fleets.html',
        fleets=fleet_list,
        current_category=category_filter,
        categories=categories
    )


@main_bp.route('/armada/<slug>')
def fleet_detail(slug):
    """Fleet Detail page"""
    fleet = Fleet.query.filter_by(slug=slug, is_active=True).first_or_404()
    related_fleets = Fleet.query.filter(
        Fleet.id != fleet.id,
        Fleet.is_active == True,
        Fleet.category == fleet.category
    ).limit(3).all()
    if not related_fleets:
        related_fleets = Fleet.query.filter(Fleet.id != fleet.id, Fleet.is_active == True).limit(3).all()

    return render_template('pages/fleet_detail.html', fleet=fleet, related_fleets=related_fleets)


@main_bp.route('/layanan')
def services():
    """Services page"""
    all_services = Service.query.filter_by(is_active=True).order_by(Service.display_order.asc()).all()
    return render_template('pages/services.html', services=all_services)


@main_bp.route('/galeri')
def gallery():
    """Gallery page with category filter"""
    category_filter = request.args.get('kategori', '').strip()
    query = Gallery.query

    if category_filter and category_filter != 'Semua':
        query = query.filter_by(category=category_filter)

    items = query.order_by(Gallery.created_at.desc()).all()
    categories = ['Semua', 'Armada', 'Perjalanan', 'Fasilitas', 'Kru']

    return render_template(
        'pages/gallery.html',
        galleries=items,
        current_category=category_filter or 'Semua',
        categories=categories
    )


@main_bp.route('/kontak', methods=['GET', 'POST'])
def contact():
    """Contact page with quick message form"""
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        phone = request.form.get('phone', '').strip()
        message = request.form.get('message', '').strip()
        subject = request.form.get('subject', 'Pertanyaan Umum')

        if not name or not phone or not message:
            flash('Harap lengkapi seluruh formulir kontak sebelum mengirim pesan.', 'danger')
        else:
            flash('Terima kasih! Pesan Anda telah kami terima. Tim ASM Transport Kebumen akan segera menghubungi Anda.', 'success')
            return redirect(url_for('main.contact'))

    return render_template('pages/contact.html')


def _authorize_booking_code(code):
    """Store booking code in visitor session so they can only view their own reservation."""
    codes = list(session.get('authorized_booking_codes', []))
    if code not in codes:
        codes.append(code)
    session['authorized_booking_codes'] = codes[-20:]
    session.modified = True


def _issue_submission_token():
    """Issue a one-time submission token to prevent accidental double submission."""
    token = uuid.uuid4().hex
    tokens = list(session.get('booking_submission_tokens', []))
    tokens.append(token)
    session['booking_submission_tokens'] = tokens[-10:]
    session.modified = True
    return token


@main_bp.route('/pemesanan', methods=['GET', 'POST'])
def booking():
    """Booking Request Form page"""
    form = BookingForm()

    # Populate fleet choices
    active_fleets = Fleet.query.filter_by(is_active=True).order_by(Fleet.name.asc()).all()
    form.fleet_id.choices = [(0, '-- Pilih Armada (Bisa Konsultasi Admin) --')] + [
        (f.id, f"{f.name} ({f.category} - {f.seat_capacity} Kursi)") for f in active_fleets
    ]

    if request.method == 'GET':
        # Pre-select fleet via ?fleet_id= or ?kategori= from hero card
        preselect_fleet_id = request.args.get('fleet_id', type=int)
        preselect_category = request.args.get('kategori', '').strip()
        if preselect_fleet_id:
            form.fleet_id.data = preselect_fleet_id
        elif preselect_category:
            matched_fleet = next((f for f in active_fleets if f.category == preselect_category), None)
            if matched_fleet:
                form.fleet_id.data = matched_fleet.id

        pickup_param = request.args.get('pickup_location', '').strip()
        dest_param = request.args.get('destination', '').strip()
        if pickup_param:
            form.pickup_location.data = pickup_param
        if dest_param:
            form.destination.data = dest_param

        submission_token = _issue_submission_token()
        return render_template('pages/booking.html', form=form, active_fleets=active_fleets, submission_token=submission_token)

    # POST handling: guard against consumed one-time submission token
    submission_token = request.form.get('submission_token', '').strip()
    consumed_tokens = dict(session.get('consumed_booking_tokens', {}))
    if submission_token and submission_token in consumed_tokens:
        existing_code = consumed_tokens[submission_token]
        _authorize_booking_code(existing_code)
        flash(f'Permintaan pemesanan dengan kode {existing_code} sudah tercatat sebelumnya.', 'info')
        return redirect(url_for('main.booking_success', booking_code=existing_code))

    if form.validate_on_submit():
        clean_phone = form.customer_phone.data.strip()
        norm_phone = normalize_whatsapp_number(clean_phone)
        clean_dest = form.destination.data.strip()
        bus_cnt = form.bus_count.data or 1

        # Guard against rapid duplicate submissions with identical key parameters
        recent_cutoff = datetime.utcnow() - timedelta(minutes=2)
        recent_candidates = Booking.query.filter(
            Booking.departure_date == form.departure_date.data,
            Booking.return_date == form.return_date.data,
            Booking.bus_count == bus_cnt,
            Booking.created_at >= recent_cutoff
        ).all()
        duplicate_booking = next(
            (
                b for b in recent_candidates
                if normalize_whatsapp_number(b.customer_phone) == norm_phone
                and b.destination.strip().lower() == clean_dest.lower()
            ),
            None
        )
        if duplicate_booking:
            if submission_token:
                consumed_tokens[submission_token] = duplicate_booking.booking_code
                session['consumed_booking_tokens'] = dict(list(consumed_tokens.items())[-10:])
            _authorize_booking_code(duplicate_booking.booking_code)
            flash(
                f'Permintaan pemesanan yang sama baru saja tercatat dengan kode {duplicate_booking.booking_code}. Pengiriman berulang dicegah otomatis.',
                'warning'
            )
            return redirect(url_for('main.booking_success', booking_code=duplicate_booking.booking_code))

        # Calculate duration
        days = (form.return_date.data - form.departure_date.data).days + 1
        if days < 1:
            days = 1

        selected_fleet_id = form.fleet_id.data if form.fleet_id.data != 0 else None

        # Ensure unique booking code
        booking_code = generate_booking_code()
        while Booking.query.filter_by(booking_code=booking_code).first():
            booking_code = generate_booking_code()

        new_booking = Booking(
            booking_code=booking_code,
            customer_name=form.customer_name.data.strip(),
            customer_phone=clean_phone,
            customer_email=form.customer_email.data.strip() if form.customer_email.data else None,
            fleet_id=selected_fleet_id,
            departure_date=form.departure_date.data,
            return_date=form.return_date.data,
            duration_days=days,
            pickup_location=form.pickup_location.data.strip(),
            destination=clean_dest,
            bus_count=bus_cnt,
            passenger_count=form.passenger_count.data,
            special_requests=form.special_requests.data.strip() if form.special_requests.data else None,
            status='Menunggu Konfirmasi'
        )

        db.session.add(new_booking)
        db.session.commit()

        # Consume token and authorize session access to this booking
        pending_tokens = [t for t in session.get('booking_submission_tokens', []) if t != submission_token]
        session['booking_submission_tokens'] = pending_tokens
        if submission_token:
            consumed_tokens[submission_token] = new_booking.booking_code
            session['consumed_booking_tokens'] = dict(list(consumed_tokens.items())[-10:])
        _authorize_booking_code(new_booking.booking_code)

        flash(
            f'Permintaan pemesanan Anda berhasil dikirim! Kode Booking Anda: {new_booking.booking_code}. Silakan lanjutkan konfirmasi ke WhatsApp admin.',
            'success'
        )
        return redirect(url_for('main.booking_success', booking_code=new_booking.booking_code))

    if not submission_token:
        submission_token = _issue_submission_token()
    return render_template('pages/booking.html', form=form, active_fleets=active_fleets, submission_token=submission_token)


@main_bp.route('/pemesanan/sukses/<booking_code>')
def booking_success(booking_code):
    """Booking Success & WhatsApp Confirmation Page"""
    authorized_codes = session.get('authorized_booking_codes', [])
    is_admin = current_user.is_authenticated and getattr(current_user, 'role', None) == 'admin'
    if booking_code not in authorized_codes and not is_admin:
        abort(403)

    booking_item = Booking.query.filter_by(booking_code=booking_code).first_or_404()
    raw_wa = SiteSetting.get('whatsapp_number', current_app.config.get('WHATSAPP_NUMBER', '62882005363151'))
    whatsapp_number = normalize_whatsapp_number(raw_wa)
    wa_link = booking_item.generate_whatsapp_link(whatsapp_number)

    return render_template(
        'pages/booking_success.html',
        booking=booking_item,
        wa_link=wa_link,
        whatsapp_number=whatsapp_number
    )

