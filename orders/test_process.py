"""Jedinični testovi poslovne logike: stanja i prelazi, uloge, simulirano plaćanje, izveštaji."""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.utils import timezone

from accounts.privacy import DeletionBlocked, delete_account
from accounts.roles import ADMINISTRATOR, KUPAC, OPERATER, assign_role, role_of
from core.models import SiteSettings
from shop.models import Category, Product

from . import payments, reports, services
from .models import Order, Payment

S = Order.Status
GOOD, DECLINED, NO_FUNDS = "4242424242424242", "4000000000000002", "4000000000009995"
NEXT_YEAR = timezone.localdate().year + 1


class ProcessBase(TestCase):
    def setUp(self):
        cat = Category.objects.create(name="Med", slug="med")
        self.honey = Product.objects.create(category=cat, name="Med", slug="med", price=Decimal("1000"), stock=10)
        shop = SiteSettings.load()
        shop.shipping_price, shop.free_shipping_over = Decimal("450"), Decimal("5000")
        shop.save()
        self.kupac = User.objects.create_user("kupac", password="x-lozinka-123")
        self.drugi = User.objects.create_user("drugi", password="x-lozinka-123")
        self.operater = assign_role(User.objects.create_user("op", password="x-lozinka-123"), OPERATER)
        self.admin = assign_role(User.objects.create_user("adm", password="x-lozinka-123"), ADMINISTRATOR)

    def order(self, qty=2, method=Order.PaymentMethod.COD, user=None):
        o = Order(first_name="Jelena", last_name="Ilić", email="j@example.com", phone="064 123 4567",
                  address="Nemanjina 5", postal_code="11000", city="Beograd", payment_method=method)
        return services.place_order(o, [services.Line(self.honey.pk, qty)], user or self.kupac)


class RoleTests(ProcessBase):
    def test_three_roles(self):
        self.assertEqual(role_of(self.kupac), KUPAC)
        self.assertEqual(role_of(self.operater), OPERATER)
        self.assertEqual(role_of(self.admin), ADMINISTRATOR)
        self.assertTrue(self.operater.is_staff)
        self.assertFalse(self.kupac.is_staff)

    def test_superuser_is_administrator(self):
        su = User.objects.create_superuser("su", "su@example.com", "x-lozinka-123")
        self.assertEqual(role_of(su), ADMINISTRATOR)

    def test_operater_has_no_user_or_settings_permissions(self):
        self.assertTrue(self.operater.has_perm("orders.change_order"))
        self.assertFalse(self.operater.has_perm("auth.view_user"))
        self.assertFalse(self.operater.has_perm("core.change_sitesettings"))
        self.assertTrue(self.admin.has_perm("auth.view_user"))


class TransitionTests(ProcessBase):
    def test_full_cod_flow_records_history_and_payment(self):
        o = self.order()
        self.assertEqual(o.status, S.NEW)
        self.assertEqual(o.get_total_cost(), Decimal("2450"))          # 2 × 1000 + dostava 450
        for st in (S.CONFIRMED, S.SHIPPED, S.DELIVERED, S.CLOSED):
            services.change_status(o, st, self.operater)
        self.assertEqual(o.history.count(), 4)
        self.assertEqual(o.history.first().changed_by, self.operater)
        pay = o.payments.get()
        self.assertEqual((pay.method, pay.status, pay.amount), ("cod", "success", Decimal("2450")))

    def test_invalid_transition_rejected(self):
        o = self.order()
        with self.assertRaises(ValidationError):
            services.change_status(o, S.DELIVERED, self.operater)        # preskače slanje
        o.refresh_from_db()
        self.assertEqual(o.status, S.NEW)

    def test_model_save_also_guards_transitions(self):
        o = self.order()
        o.status = S.CLOSED
        with self.assertRaises(ValidationError):
            o.save()

    def test_closed_is_final(self):
        self.assertEqual(Order.TRANSITIONS[S.CLOSED], set())

    def test_customer_cannot_ship(self):
        o = self.order()
        with self.assertRaises(PermissionDenied):
            services.change_status(o, S.CONFIRMED, self.kupac)

    def test_customer_can_cancel_own_new_order_but_not_others(self):
        o = self.order()
        with self.assertRaises(PermissionDenied):
            services.change_status(o, S.CANCELLED, self.drugi)
        services.change_status(o, S.CANCELLED, self.kupac)
        self.honey.refresh_from_db()
        self.assertEqual(self.honey.stock, 10)

    def test_only_admin_reopens_cancelled(self):
        o = self.order()
        services.change_status(o, S.CANCELLED, self.kupac)
        with self.assertRaises(PermissionDenied):
            services.change_status(o, S.NEW, self.operater)
        services.change_status(o, S.NEW, self.admin)
        self.honey.refresh_from_db()
        self.assertEqual(self.honey.stock, 8)

    def test_return_flow_returns_stock(self):
        o = self.order(3)
        for st in (S.CONFIRMED, S.SHIPPED, S.DELIVERED):
            services.change_status(o, st, self.operater)
        services.change_status(o, S.RETURN_REQUESTED, self.kupac)
        services.change_status(o, S.RETURNED, self.operater)
        self.honey.refresh_from_db()
        self.assertEqual(self.honey.stock, 10)

    def test_return_not_allowed_after_14_days(self):
        o = self.order()
        for st in (S.CONFIRMED, S.SHIPPED, S.DELIVERED):
            services.change_status(o, st, self.operater)
        o.history.update(created=timezone.now() - timedelta(days=20))
        with self.assertRaises(PermissionDenied):
            services.change_status(o, S.RETURN_REQUESTED, self.kupac)

    def test_not_enough_stock_raises_order_problem(self):
        with self.assertRaises(services.OrderProblem):
            self.order(qty=11)
        self.assertFalse(Order.objects.exists())                         # transakcija poništena


class PaymentSimulatorTests(TestCase):
    def test_luhn(self):
        self.assertTrue(payments.luhn_ok(GOOD))
        self.assertFalse(payments.luhn_ok("4242424242424241"))

    def test_bad_card_data(self):
        with self.assertRaises(payments.CardDataError):
            payments.charge("1234", 1, NEXT_YEAR, "123", Decimal("10"))
        with self.assertRaises(payments.CardDataError):
            payments.charge(GOOD, 1, 2001, "123", Decimal("10"))       # istekla
        with self.assertRaises(payments.CardDataError):
            payments.charge(GOOD, 1, NEXT_YEAR, "12", Decimal("10"))   # CVV

    def test_results(self):
        ok = payments.charge("4242 4242 4242 4242", 12, NEXT_YEAR, "123", Decimal("10"))
        self.assertTrue(ok.success)
        self.assertTrue(ok.transaction_id.startswith("SIM-"))
        no = payments.charge(NO_FUNDS, 12, NEXT_YEAR, "123", Decimal("10"))
        self.assertFalse(no.success)
        self.assertIn("sredstava", no.reason)


class CardPaymentTests(ProcessBase):
    def test_failed_then_successful_payment(self):
        o = self.order(method=Order.PaymentMethod.CARD)
        p1 = services.pay_with_card(o, self.kupac, DECLINED, 12, NEXT_YEAR, "123")
        o.refresh_from_db()
        self.assertEqual((p1.status, o.status), (Payment.Result.FAILED, S.NEW))
        p2 = services.pay_with_card(o, self.kupac, GOOD, 12, NEXT_YEAR, "123")
        o.refresh_from_db()
        self.assertEqual((p2.status, o.status, p2.card_last4), (Payment.Result.SUCCESS, S.PAID, "4242"))
        self.assertTrue(o.is_paid)

    def test_card_number_never_stored(self):
        o = self.order(method=Order.PaymentMethod.CARD)
        services.pay_with_card(o, self.kupac, GOOD, 12, NEXT_YEAR, "123")
        stored = " ".join(str(v) for v in Payment.objects.values_list().get())
        self.assertNotIn(GOOD, stored)

    def test_cannot_pay_twice_or_someone_elses(self):
        o = self.order(method=Order.PaymentMethod.CARD)
        with self.assertRaises(PermissionDenied):
            services.pay_with_card(o, self.drugi, GOOD, 12, NEXT_YEAR, "123")
        services.pay_with_card(o, self.kupac, GOOD, 12, NEXT_YEAR, "123")
        with self.assertRaises(ValidationError):
            services.pay_with_card(o, self.kupac, GOOD, 12, NEXT_YEAR, "123")


class ReportTests(ProcessBase):
    def test_reports_with_date_filter(self):
        a = self.order(2)                                                # 2.450, realizovana
        services.change_status(a, S.CONFIRMED, self.operater)
        b = self.order(1)                                                # otkazana – ne ulazi u promet
        services.change_status(b, S.CANCELLED, self.kupac)
        old = self.order(1)
        services.change_status(old, S.CONFIRMED, self.operater)
        Order.objects.filter(pk=old.pk).update(created=timezone.now() - timedelta(days=60))
        today = timezone.localdate()
        r = reports.revenue_by_period(today - timedelta(days=7), today)
        self.assertEqual(r["totals"]["orders"], 1)
        self.assertEqual(r["totals"]["total"], Decimal("2450"))
        self.assertEqual(reports.top_products(today, today)[0]["quantity"], 2)
        self.assertEqual(reports.top_customers(today, today)[0]["orders"], 1)
        all_time = reports.revenue_by_period(date(2000, 1, 1), today, "mesec")
        self.assertEqual(all_time["totals"]["orders"], 2)

    def test_payments_report_counts_failed(self):
        o = self.order(method=Order.PaymentMethod.CARD)
        services.pay_with_card(o, self.kupac, DECLINED, 12, NEXT_YEAR, "123")
        services.pay_with_card(o, self.kupac, GOOD, 12, NEXT_YEAR, "123")
        today = timezone.localdate()
        p = reports.payments_summary(today, today)
        self.assertEqual((p["card_attempts"], p["card_failed"], p["card_failure_rate"]), (2, 1, 50.0))


class PrivacyTests(ProcessBase):
    def test_delete_blocked_while_order_active(self):
        self.order()
        with self.assertRaises(DeletionBlocked):
            delete_account(self.kupac)

    def test_delete_anonymizes_cancelled_and_detaches_orders(self):
        o = self.order()
        services.change_status(o, S.CANCELLED, self.kupac)
        delete_account(self.kupac)
        self.assertFalse(User.objects.filter(username="kupac").exists())
        o.refresh_from_db()
        self.assertIsNone(o.user)
        self.assertEqual(o.first_name, "Obrisan")
        self.assertNotIn("Nemanjina", o.address)


class RefundTests(ProcessBase):
    def test_cancel_paid_card_order_refunds_money(self):
        o = self.order(method=Order.PaymentMethod.CARD)
        services.pay_with_card(o, self.kupac, DECLINED, 12, NEXT_YEAR, "123")
        services.pay_with_card(o, self.kupac, GOOD, 12, NEXT_YEAR, "123")
        o.refresh_from_db()
        services.change_status(o, S.CANCELLED, self.operater)
        refund = o.payments.get(kind=Payment.Kind.REFUND)
        self.assertEqual((refund.amount, refund.method, refund.card_last4), (Decimal("2450"), "card", "4242"))
        self.assertTrue(refund.transaction_id.startswith("SIM-R-"))
        self.assertEqual(o.paid_amount(), Decimal("0"))
        self.assertTrue(o.is_refunded)

    def test_return_of_cod_order_refunds_collected_amount(self):
        o = self.order()
        for st in (S.CONFIRMED, S.SHIPPED, S.DELIVERED):
            services.change_status(o, st, self.operater)
        self.assertEqual(o.paid_amount(), Decimal("2450"))              # kurir naplatio
        services.change_status(o, S.RETURN_REQUESTED, self.kupac)
        services.change_status(o, S.RETURNED, self.operater)
        self.assertEqual(o.payments.filter(kind=Payment.Kind.REFUND).count(), 1)
        self.assertEqual(o.paid_amount(), Decimal("0"))

    def test_cancel_unpaid_order_has_no_refund(self):
        o = self.order(method=Order.PaymentMethod.CARD)
        services.pay_with_card(o, self.kupac, DECLINED, 12, NEXT_YEAR, "123")   # samo odbijena
        services.change_status(o, S.CANCELLED, self.kupac)
        self.assertFalse(o.payments.filter(kind=Payment.Kind.REFUND).exists())

    def test_refunds_in_payments_report(self):
        o = self.order(method=Order.PaymentMethod.CARD)
        services.pay_with_card(o, self.kupac, GOOD, 12, NEXT_YEAR, "123")
        o.refresh_from_db()
        services.change_status(o, S.CANCELLED, self.operater)
        today = timezone.localdate()
        p = reports.payments_summary(today, today)
        self.assertEqual((p["refunds_count"], p["refunds_amount"]), (1, Decimal("2450")))
        self.assertEqual(p["card_attempts"], 1)                          # povraćaj nije pokušaj plaćanja
