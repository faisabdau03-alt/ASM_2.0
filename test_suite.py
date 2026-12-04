import re
import urllib.parse
import unittest
from datetime import date, timedelta
from app import create_app
from app.extensions import db
from app.models import User, Fleet, Booking, Service, Gallery, Testimonial, SiteSetting
from seed import seed_data


class ASMTransportTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app('testing')
        self.client = self.app.test_client()
        self.app_context = self.app.app_context()
        self.app_context.push()
        seed_data(self.app)

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    def login_admin(self):
        return self.client.post('/admin/login', data={
            'username': 'admin',
            'password': 'adminasm2026'
        }, follow_redirects=True)

    # 1. Public Routes
    def test_homepage(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('ASM', html)
        self.assertIn('Perjalanan Nyaman, Kenangan Berkesan', html)
        # Consultation WhatsApp button should NOT contain a booking code
        self.assertIn('https://wa.me/62882005363151?text=', html)
        self.assertNotIn('Kode Booking', html)

    def test_about_page(self):
        response = self.client.get('/profil')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Profil Perusahaan', response.get_data(as_text=True))
        self.assertIn('Visi Kami', response.get_data(as_text=True))

    def test_fleets_catalog(self):
        response = self.client.get('/armada')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Katalog Armada Bus', response.get_data(as_text=True))

        response_filtered = self.client.get('/armada?kategori=Big+Bus')
        self.assertEqual(response_filtered.status_code, 200)

    def test_fleet_detail(self):
        fleet = Fleet.query.first()
        self.assertIsNotNone(fleet)
        response = self.client.get(f'/armada/{fleet.slug}')
        self.assertEqual(response.status_code, 200)
        self.assertIn(fleet.name, response.get_data(as_text=True))
        self.assertIn('Spesifikasi Kendaraan', response.get_data(as_text=True))

    def test_services_page(self):
        response = self.client.get('/layanan')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Layanan Transportasi Kami', response.get_data(as_text=True))

    def test_gallery_page(self):
        response = self.client.get('/galeri')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Galeri Dokumentasi', response.get_data(as_text=True))

    def test_contact_page(self):
        response = self.client.get('/kontak')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Kantor Operasional & Reservasi', response.get_data(as_text=True))

    # 2. Booking Flow: Submit -> DB Save -> Unique Code -> Admin Visibility -> WhatsApp Link
    def test_booking_submission_and_admin_visibility(self):
        fleet = Fleet.query.first()
        dep = (date.today() + timedelta(days=10)).strftime('%Y-%m-%d')
        ret = (date.today() + timedelta(days=12)).strftime('%Y-%m-%d')

        get_res = self.client.get('/pemesanan')
        self.assertEqual(get_res.status_code, 200)
        token_match = re.search(r'name="submission_token"\s+value="([^"]*)"', get_res.get_data(as_text=True))
        token = token_match.group(1) if token_match else ''

        post_data = {
            'submission_token': token,
            'customer_name': 'Bpk. Testing Otomatis',
            'customer_phone': '081299988899',
            'customer_email': 'testing@example.com',
            'fleet_id': fleet.id if fleet else 0,
            'departure_date': dep,
            'return_date': ret,
            'pickup_location': 'Kebumen Kota',
            'destination': 'Semarang - Solo',
            'bus_count': 2,
            'passenger_count': 70,
            'special_requests': 'Butuh unit dengan pendingin AC ekstra dingin.'
        }

        response = self.client.post('/pemesanan', data=post_data, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('Permintaan Pemesanan Berhasil Dikirim', html)

        # Verify saved in DB
        booking = Booking.query.filter_by(customer_phone='081299988899').first()
        self.assertIsNotNone(booking)
        self.assertEqual(booking.duration_days, 3)
        self.assertEqual(booking.bus_count, 2)
        self.assertEqual(booking.passenger_count, 70)
        self.assertEqual(booking.status, 'Menunggu Konfirmasi')
        self.assertTrue(booking.booking_code.startswith('ASM-'))
        self.assertIn(booking.booking_code, html)

        # Verify WhatsApp confirmation link carries booking summary & booking code
        wa_match = re.search(r'href="(https://wa\.me/[^"]+)"[^>]*>\s*<i class="fa-brands fa-whatsapp[^>]*></i>\s*Konfirmasi ke WhatsApp Admin', html)
        self.assertIsNotNone(wa_match)
        decoded_wa = urllib.parse.unquote(wa_match.group(1))
        self.assertIn('https://wa.me/62882005363151?text=', decoded_wa)
        self.assertIn(booking.booking_code, decoded_wa)
        self.assertIn('Semarang - Solo', decoded_wa)
        self.assertIn('2 Unit Bus', decoded_wa)

        # Submit a second booking to verify unique booking code
        post_data2 = dict(post_data, submission_token='', customer_name='Ibu Uji Unik', customer_phone='085711122233', destination='Bandung')
        res2 = self.client.post('/pemesanan', data=post_data2, follow_redirects=True)
        self.assertEqual(res2.status_code, 200)
        booking2 = Booking.query.filter_by(customer_phone='085711122233').first()
        self.assertIsNotNone(booking2)
        self.assertNotEqual(booking.booking_code, booking2.booking_code)

        # Verify appears in Admin Dashboard & Admin Bookings search/filter
        self.login_admin()
        dash_res = self.client.get('/admin/dashboard')
        self.assertEqual(dash_res.status_code, 200)
        self.assertIn(booking.booking_code, dash_res.get_data(as_text=True))

        list_res = self.client.get(f'/admin/bookings?q={booking.booking_code}&status=Menunggu+Konfirmasi&tanggal_dari={dep}&tanggal_sampai={dep}')
        self.assertEqual(list_res.status_code, 200)
        list_html = list_res.get_data(as_text=True)
        self.assertIn('Bpk. Testing Otomatis', list_html)
        self.assertNotIn('Ibu Uji Unik', list_html)

    # 3. Validation Tests (Incomplete data, invalid WA phone, past date)
    def test_booking_validation_errors(self):
        initial_count = Booking.query.count()
        bad_payload = {
            'customer_name': '  ',
            'customer_phone': 'abc123',
            'departure_date': (date.today() - timedelta(days=1)).strftime('%Y-%m-%d'),
            'return_date': (date.today() - timedelta(days=2)).strftime('%Y-%m-%d'),
            'pickup_location': '',
            'destination': '',
            'bus_count': 0,
            'passenger_count': 0
        }
        res = self.client.post('/pemesanan', data=bad_payload, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(Booking.query.count(), initial_count)
        html = res.get_data(as_text=True)
        self.assertIn('Nomor WhatsApp', html)
        self.assertIn('masa lalu', html)

    # 4. Double-submission Prevention
    def test_booking_duplicate_prevention(self):
        dep = (date.today() + timedelta(days=15)).strftime('%Y-%m-%d')
        ret = (date.today() + timedelta(days=16)).strftime('%Y-%m-%d')

        get_res = self.client.get('/pemesanan')
        token_match = re.search(r'name="submission_token"\s+value="([^"]*)"', get_res.get_data(as_text=True))
        token = token_match.group(1)

        payload = {
            'submission_token': token,
            'customer_name': 'Bpk. Anti Duplikat',
            'customer_phone': '081344556677',
            'fleet_id': 0,
            'departure_date': dep,
            'return_date': ret,
            'pickup_location': 'Alun-Alun Kebumen',
            'destination': 'Malang',
            'bus_count': 1,
            'passenger_count': 40
        }

        # First submit
        res1 = self.client.post('/pemesanan', data=payload, follow_redirects=True)
        self.assertEqual(res1.status_code, 200)
        self.assertEqual(Booking.query.filter_by(customer_phone='081344556677').count(), 1)

        # Replay with same token
        res2 = self.client.post('/pemesanan', data=payload, follow_redirects=True)
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(Booking.query.filter_by(customer_phone='081344556677').count(), 1)

        # Resubmit identical payload even without token within 2 minutes
        payload_no_token = dict(payload, submission_token='')
        res3 = self.client.post('/pemesanan', data=payload_no_token, follow_redirects=True)
        self.assertEqual(res3.status_code, 200)
        self.assertEqual(Booking.query.filter_by(customer_phone='081344556677').count(), 1)

    # 5. Privacy & Security: Unauthorized booking view & unauthenticated admin access
    def test_booking_privacy_and_auth_protection(self):
        demo_booking = Booking.query.first()
        self.assertIsNotNone(demo_booking)

        # Anonymous visitor without booking in session cannot view another customer's reservation
        priv_res = self.client.get(f'/pemesanan/sukses/{demo_booking.booking_code}')
        self.assertEqual(priv_res.status_code, 403)

        # Public login page must NOT expose demo credentials
        login_page = self.client.get('/admin/login')
        self.assertEqual(login_page.status_code, 200)
        self.assertNotIn('adminasm2026', login_page.get_data(as_text=True))

    def test_admin_requires_login(self):
        for route in ['/admin/dashboard', '/admin/bookings', '/admin/fleets', '/admin/settings']:
            response = self.client.get(route)
            self.assertEqual(response.status_code, 302)
            self.assertIn('/admin/login', response.headers['Location'])

    def test_admin_login_logout(self):
        res_fail = self.client.post('/admin/login', data={'username': 'admin', 'password': 'wrong'}, follow_redirects=True)
        self.assertIn('Kredensial login tidak cocok', res_fail.get_data(as_text=True))

        res_success = self.login_admin()
        self.assertEqual(res_success.status_code, 200)
        self.assertIn('Ringkasan Operasional & Dashboard', res_success.get_data(as_text=True))

        res_logout = self.client.get('/admin/logout', follow_redirects=True)
        self.assertIn('berhasil keluar', res_logout.get_data(as_text=True))

    # 6. Admin Booking Status Update (including Ditolak & Selesai) and Delete
    def test_booking_status_update_and_delete(self):
        self.login_admin()
        booking = Booking.query.first()
        self.assertIsNotNone(booking)

        for status_val in ['Dikonfirmasi', 'Ditolak', 'Selesai']:
            res_update = self.client.post(f'/admin/bookings/{booking.id}', data={
                'status': status_val,
                'admin_notes': f'Status diubah ke {status_val}'
            }, follow_redirects=True)
            self.assertEqual(res_update.status_code, 200)
            db.session.refresh(booking)
            self.assertEqual(booking.status, status_val)
            self.assertEqual(booking.admin_notes, f'Status diubah ke {status_val}')

        # Delete booking
        bid = booking.id
        res_del = self.client.post(f'/admin/bookings/{bid}/delete', follow_redirects=True)
        self.assertEqual(res_del.status_code, 200)
        self.assertIsNone(db.session.get(Booking, bid))

    # 7. Fleet CRUD in Admin
    def test_fleet_crud(self):
        self.login_admin()

        res_create = self.client.post('/admin/fleets/new', data={
            'name': 'Unit Test Bus 99',
            'category': 'Big Bus',
            'seat_capacity': 50,
            'seat_configuration': '2-2',
            'facilities': 'AC, TV, Audio Karaoke',
            'description': 'Deskripsi unit test bus',
            'transmission': 'Manual 6-Speed',
            'chassis_engine': 'Hino RK8',
            'price_estimate': 'Rp 3.000.000 / Hari',
            'status': 'Tersedia',
            'is_featured': True,
            'is_active': True
        }, follow_redirects=True)
        self.assertEqual(res_create.status_code, 200)
        created_fleet = Fleet.query.filter_by(name='Unit Test Bus 99').first()
        self.assertIsNotNone(created_fleet)

        res_edit = self.client.post(f'/admin/fleets/{created_fleet.id}/edit', data={
            'name': 'Unit Test Bus 99 Edited',
            'category': 'Big Bus',
            'seat_capacity': 52,
            'seat_configuration': '2-2',
            'facilities': 'AC, TV, Audio Karaoke, WiFi',
            'description': 'Deskripsi diedit',
            'transmission': 'Manual 6-Speed',
            'chassis_engine': 'Hino RK8',
            'price_estimate': 'Rp 3.200.000 / Hari',
            'status': 'Beroperasi',
            'is_featured': False,
            'is_active': True
        }, follow_redirects=True)
        self.assertEqual(res_edit.status_code, 200)
        db.session.refresh(created_fleet)
        self.assertEqual(created_fleet.seat_capacity, 52)
        self.assertEqual(created_fleet.status, 'Beroperasi')

        res_del = self.client.post(f'/admin/fleets/{created_fleet.id}/delete', follow_redirects=True)
        self.assertEqual(res_del.status_code, 200)
        self.assertIsNone(Fleet.query.filter_by(name='Unit Test Bus 99 Edited').first())

    # 8. Service CRUD & Site Settings Update
    def test_service_crud(self):
        self.login_admin()
        res = self.client.post('/admin/services/new', data={
            'title': 'Layanan Uji Coba',
            'short_description': 'Ringkasan layanan uji coba',
            'full_description': 'Deskripsi lengkap',
            'icon': 'fa-solid fa-star',
            'display_order': 99,
            'is_active': True
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        serv = Service.query.filter_by(title='Layanan Uji Coba').first()
        self.assertIsNotNone(serv)

        res_del = self.client.post(f'/admin/services/{serv.id}/delete', follow_redirects=True)
        self.assertEqual(res_del.status_code, 200)
        self.assertIsNone(Service.query.filter_by(title='Layanan Uji Coba').first())

    def test_site_settings_update(self):
        self.login_admin()
        res = self.client.post('/admin/settings', data={
            'company_name': 'ASM Transport Kebumen V2',
            'tagline': 'Perjalanan Nyaman, Kenangan Berkesan',
            'whatsapp_number': '62882005363151',
            'office_phone': '0882005363151',
            'office_email': 'kontak@asmtransport.id',
            'address': 'Jl. Raya Kebumen KM 5, Kebumen',
            'operating_hours': '24 Jam Reservasi',
            'about_summary': 'Tentang ASM Transport',
            'instagram_url': 'https://instagram.com',
            'facebook_url': 'https://facebook.com',
            'tiktok_url': 'https://tiktok.com',
            'youtube_url': 'https://youtube.com'
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(SiteSetting.get('company_name'), 'ASM Transport Kebumen V2')


if __name__ == '__main__':
    unittest.main()
