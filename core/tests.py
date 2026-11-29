from core.services.payment_service import process_payment_result
from core.services.ledger_service import (
    create_invoice_journal_entry,
    create_payment_journal_entry,
    post_journal_entry,
)
from django.core.exceptions import ValidationError as DjangoValidationError
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import close_old_connections
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.test import TransactionTestCase
from rest_framework.test import APITestCase, APIClient
from rest_framework import status

from .models import (
    Business,
    Customer,
    Invoice,
    Payment,
    Account,
    JournalEntry,
    JournalLine,
)

User = get_user_model()


class BusinessVisibilitySecurityTests(APITestCase):

    def setUp(self):
        self.user1 = User.objects.create_user(
            username="user_one",
            password="TestPass123!"
        )

        self.user2 = User.objects.create_user(
            username="user_two",
            password="TestPass123!"
        )

        self.business1 = Business.objects.create(
            owner=self.user1,
            name="User One Business",
            email="one@example.com"
        )

        self.business2 = Business.objects.create(
            owner=self.user2,
            name="User Two Business",
            email="two@example.com"
        )

    def test_user_can_see_own_business(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get("/api/businesses/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["name"],
            "User One Business"
        )

    def test_user_cannot_see_other_users_business(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get("/api/businesses/")

        business_names = [
            business["name"] for business in response.data
        ]

        self.assertNotIn("User Two Business", business_names)

    def test_user_cannot_access_other_users_business_detail(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            f"/api/businesses/{self.business2.id}/"
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
    
class CustomerSecurityTests(APITestCase):

    def setUp(self):
        self.user1 = User.objects.create_user(
            username="customer_user_one",
            password="TestPass123!"
        )

        self.user2 = User.objects.create_user(
            username="customer_user_two",
            password="TestPass123!"
        )

        self.business1 = Business.objects.create(
            owner=self.user1,
            name="Business One",
            email="business1@example.com"
        )

        self.business2 = Business.objects.create(
            owner=self.user2,
            name="Business Two",
            email="business2@example.com"
        )

        self.customer1 = Customer.objects.create(
            business=self.business1,
            name="Customer One",
            email="customer1@example.com"
        )

        self.customer2 = Customer.objects.create(
            business=self.business2,
            name="Customer Two",
            email="customer2@example.com"
        )

    def test_user_can_see_own_customers(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get("/api/customers/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["name"], "Customer One")

    def test_user_cannot_access_other_users_customer(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            f"/api/customers/{self.customer2.id}/"
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user_cannot_create_customer_for_other_business(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.post(
            "/api/customers/",
            {
                "business": self.business2.id,
                "name": "Unauthorized Customer",
                "email": "unauthorized@example.com"
            }
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    
class InvoiceSecurityTests(APITestCase):

    def setUp(self):
        from datetime import date, timedelta

        self.user1 = User.objects.create_user(
            username="invoice_user_one",
            password="TestPass123!"
        )

        self.user2 = User.objects.create_user(
            username="invoice_user_two",
            password="TestPass123!"
        )

        self.business1 = Business.objects.create(
            owner=self.user1,
            name="Invoice Business One",
            email="invoice1@example.com"
        )

        self.business2 = Business.objects.create(
            owner=self.user2,
            name="Invoice Business Two",
            email="invoice2@example.com"
        )

        self.customer1 = Customer.objects.create(
            business=self.business1,
            name="Invoice Customer One",
            email="customer1@example.com"
        )

        self.customer2 = Customer.objects.create(
            business=self.business2,
            name="Invoice Customer Two",
            email="customer2@example.com"
        )

        self.invoice2 = Invoice.objects.create(
            business=self.business2,
            customer=self.customer2,
            invoice_number="SEC-INV-002",
            amount="5000.00",
            due_date=date.today() + timedelta(days=10)
        )

    def test_user_can_only_see_own_invoices(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get("/api/invoices/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

    def test_user_cannot_access_other_users_invoice(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            f"/api/invoices/{self.invoice2.id}/"
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user_cannot_create_invoice_for_other_business(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.post(
            "/api/invoices/",
            {
                "business": self.business2.id,
                "customer": self.customer2.id,
                "invoice_number": "SEC-INV-003",
                "amount": "3000.00",
                "due_date": "2027-01-15"
            }
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    
class PaymentSecurityTests(APITestCase):

    def setUp(self):
        from datetime import date, timedelta

        self.user1 = User.objects.create_user(
            username="payment_user_one",
            password="TestPass123!"
        )

        self.user2 = User.objects.create_user(
            username="payment_user_two",
            password="TestPass123!"
        )

        self.business1 = Business.objects.create(
            owner=self.user1,
            name="Payment Business One",
            email="payment1@example.com"
        )

        self.business2 = Business.objects.create(
            owner=self.user2,
            name="Payment Business Two",
            email="payment2@example.com"
        )

        self.customer2 = Customer.objects.create(
            business=self.business2,
            name="Payment Customer Two",
            email="customer2@example.com"
        )

        self.invoice2 = Invoice.objects.create(
            business=self.business2,
            customer=self.customer2,
            invoice_number="PAY-SEC-INV-002",
            amount="5000.00",
            due_date=date.today() + timedelta(days=10)
        )

        self.payment2 = Payment.objects.create(
            invoice=self.invoice2,
            payment_id="PAY-SEC-002",
            amount="1000.00",
            payment_method="UPI",
            status="SUCCESS"
        )

    def test_user_cannot_see_other_users_payments(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get("/api/payments/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

    def test_user_cannot_access_other_users_payment(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            f"/api/payments/{self.payment2.id}/"
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user_cannot_create_payment_for_other_users_invoice(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.post(
            "/api/payments/",
            {
                "invoice": self.invoice2.id,
                "payment_id": "UNAUTHORIZED-PAY-001",
                "amount": "1000.00",
                "payment_method": "UPI",
                "status": "SUCCESS"
            }
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    

class InvoiceFinancialTests(APITestCase):

    def setUp(self):
        from datetime import date, timedelta

        self.user = User.objects.create_user(
            username="finance_test_user",
            password="TestPass123!"
        )

        self.client.force_authenticate(user=self.user)

        self.business = Business.objects.create(
            owner=self.user,
            name="Finance Test Business",
            email="finance@example.com"
        )

        self.customer = Customer.objects.create(
            business=self.business,
            name="Finance Customer",
            email="financecustomer@example.com"
        )

        self.invoice = Invoice.objects.create(
            business=self.business,
            customer=self.customer,
            invoice_number="FIN-TEST-001",
            amount="10000.00",
            due_date=date.today() + timedelta(days=10)
        )

    def create_payment(self, payment_id, amount, payment_status):
        return self.client.post(
            "/api/payments/",
            {
                "invoice": self.invoice.id,
                "payment_id": payment_id,
                "amount": str(amount),
                "payment_method": "UPI",
                "status": payment_status
            },
            format="json"
        )

    def test_partial_payment_keeps_invoice_pending(self):
        response = self.create_payment(
            "FIN-PAY-001", 4000, "SUCCESS"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, "PENDING")
    def test_full_payment_marks_invoice_paid(self):
        self.create_payment("FIN-PAY-002", 4000, "SUCCESS")
        self.create_payment("FIN-PAY-003", 6000, "SUCCESS")

        # Simulate trusted server-side payment confirmation.
        Payment.objects.filter(
            payment_id__in=["FIN-PAY-002", "FIN-PAY-003"]
        ).update(status="SUCCESS")

        # Reload invoice from database before recalculating.
        self.invoice.refresh_from_db()
        self.invoice.update_status()
        self.invoice.refresh_from_db()

        self.assertEqual(self.invoice.status, "PAID")

    def test_failed_payment_does_not_mark_invoice_paid(self):
        response = self.create_payment(
            "FIN-PAY-004", 10000, "FAILED"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, "PENDING")

    def test_overpayment_is_rejected(self):
        response = self.create_payment(
            "FIN-PAY-005", 11000, "SUCCESS"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

    def test_zero_payment_is_rejected(self):
        response = self.create_payment(
            "FIN-PAY-ZERO", 0, "SUCCESS"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

    def test_negative_payment_is_rejected(self):
        response = self.create_payment(
            "FIN-PAY-NEGATIVE", -500, "SUCCESS"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

    def test_duplicate_payment_id_is_rejected(self):
        first_response = self.create_payment(
            "FIN-PAY-DUPLICATE", 2000, "SUCCESS"
        )

        self.assertEqual(
            first_response.status_code,
            status.HTTP_201_CREATED
        )

        second_response = self.create_payment(
            "FIN-PAY-DUPLICATE", 2000, "SUCCESS"
        )

        self.assertEqual(
            second_response.status_code,
            status.HTTP_400_BAD_REQUEST
        )   
    

    def test_successful_payment_cannot_be_deleted(self):
        payment = self.create_payment(
            "PAY-DELETE-TEST",
            "10000.00",
            "PENDING"
        )

        Payment.objects.filter(pk=payment.data['id']).update(
            status="SUCCESS"
        )

        self.invoice.refresh_from_db()
        self.invoice.update_status()
        self.invoice.refresh_from_db()

        self.assertEqual(self.invoice.status, "PAID")

        response = self.client.delete(
            f"/api/payments/{payment.data['id']}/"
        )

        self.assertEqual(response.status_code, 400)

        self.assertTrue(
            Payment.objects.filter(pk=payment.data['id']).exists()
        )

        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, "PAID")
    
    
    
    
    def test_updating_payment_recalculates_invoice(self):
        self.create_payment("FIN-PAY-UPDATE", 10000, "SUCCESS")

        # Simulate trusted server-side payment confirmation.
        Payment.objects.filter(
            payment_id="FIN-PAY-UPDATE"
        ).update(status="SUCCESS")

        self.invoice.refresh_from_db()
        self.invoice.update_status()
        self.invoice.refresh_from_db()

        self.assertEqual(self.invoice.status, "PAID")

        payment = Payment.objects.get(
            payment_id="FIN-PAY-UPDATE"
        )

        response = self.client.patch(
            f"/api/payments/{payment.id}/",
            {"amount": "5000.00"},
            format="json"
        )

        # Successful payments must not be editable.
        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, "PAID")

        payment.refresh_from_db()
        self.assertEqual(payment.amount, Decimal("10000.00"))



    
    def test_updating_payment_to_overpayment_is_rejected(self):
        self.create_payment("FIN-PAY-UPDATE-OVER", 5000, "SUCCESS")

        payment = Payment.objects.get(
            payment_id="FIN-PAY-UPDATE-OVER"
        )

        response = self.client.patch(
            f"/api/payments/{payment.id}/",
            {"amount": "12000.00"},
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

    def test_past_due_invoice_becomes_overdue(self):
        from datetime import timedelta
        from django.utils import timezone

        overdue_invoice = Invoice.objects.create(
            business=self.business,
            customer=self.customer,
            invoice_number="FIN-TEST-OVERDUE",
            amount="3000.00",
            due_date=timezone.localdate() - timedelta(days=1)
        )

        overdue_invoice.refresh_from_db()
        overdue_invoice.update_status()

        self.assertEqual(overdue_invoice.status, "OVERDUE")
    def test_successful_payment_cannot_be_moved_to_another_invoice(self):
        second_invoice = Invoice.objects.create(
            business=self.business,
            customer=self.customer,
            invoice_number="FIN-TEST-002",
            amount="10000.00",
            due_date=self.invoice.due_date
        )

        payment_response = self.create_payment(
            "PAY-MOVE-TEST",
            "10000.00",
            "PENDING"
        )

        payment_id = payment_response.data['id']

        Payment.objects.filter(
            pk=payment_id
        ).update(status="SUCCESS")

        invoice = Invoice.objects.get(pk=self.invoice.pk)
        invoice.update_status()

        response = self.client.patch(
            f"/api/payments/{payment_id}/",
            {"invoice": second_invoice.id},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

        payment = Payment.objects.get(pk=payment_id)

        self.assertEqual(
            payment.invoice_id,
            invoice.id
        )
    def test_payment_service_confirms_successful_payment(self):
        payment_response = self.create_payment(
            "PAY-SERVICE-SUCCESS",
            "10000.00",
            "PENDING"
        )

        payment_id = payment_response.data['id']

        payment = Payment.objects.get(pk=payment_id)

        result = process_payment_result(
            payment.payment_id,
            'SUCCESS'
        )

        payment.refresh_from_db()
        self.invoice.refresh_from_db()

        self.assertEqual(result.status, 'SUCCESS')
        self.assertEqual(payment.status, 'SUCCESS')
        self.assertEqual(self.invoice.status, 'PAID')
    
    def test_payment_service_marks_payment_as_failed(self):
        payment_response = self.create_payment(
            "PAY-SERVICE-FAILED",
            "10000.00",
            "PENDING"
        )

        payment_id = payment_response.data['id']
        payment = Payment.objects.get(pk=payment_id)

        result = process_payment_result(
            payment.payment_id,
            'FAILED'
        )

        payment.refresh_from_db()
        self.invoice.refresh_from_db()

        self.assertEqual(result.status, 'FAILED')
        self.assertEqual(payment.status, 'FAILED')
        self.assertEqual(self.invoice.status, 'PENDING')
        
    def test_failed_payment_does_not_create_journal_entry(self):
        payment_response = self.create_payment(
        "PAY-FAILED-LEDGER",
        "10000.00",
        "PENDING"
    )
        payment = Payment.objects.get(
        pk=payment_response.data['id']
    )
        process_payment_result(
        payment.payment_id,
        'FAILED'
    )
        self.assertFalse(
        JournalEntry.objects.filter(
            business=self.invoice.business,
            reference=f"PAYMENT-{payment.payment_id}"
        ).exists()
    )

    
    def test_duplicate_payment_success_confirmation_is_idempotent(self):
        payment_response = self.create_payment(
            "PAY-DUPLICATE-SUCCESS",
            "10000.00",
            "PENDING"
        )

        payment_id = payment_response.data['id']
        payment = Payment.objects.get(pk=payment_id)

        first_result = process_payment_result(
            payment.payment_id,
            'SUCCESS'
        )

        second_result = process_payment_result(
            payment.payment_id,
            'SUCCESS'
        )

        payment.refresh_from_db()
        self.invoice.refresh_from_db()

        self.assertEqual(first_result.status, 'SUCCESS')
        self.assertEqual(second_result.status, 'SUCCESS')
        self.assertEqual(payment.status, 'SUCCESS')
        self.assertEqual(self.invoice.status, 'PAID')
        self.assertEqual(payment.payments.count() if hasattr(payment, 'payments') else Payment.objects.filter(pk=payment.pk).count(), 1)
            
    def test_successful_payment_cannot_be_changed_to_failed(self):
        payment_response = self.create_payment(
            "PAY-CONFLICT-STATUS",
            "10000.00",
            "PENDING"
        )

        payment_id = payment_response.data['id']
        payment = Payment.objects.get(pk=payment_id)

        process_payment_result(payment.payment_id, 'SUCCESS')

        with self.assertRaises(DjangoValidationError):
            process_payment_result(payment.payment_id, 'FAILED')

        payment.refresh_from_db()
        self.invoice.refresh_from_db()

        self.assertEqual(payment.status, 'SUCCESS')
        self.assertEqual(self.invoice.status, 'PAID')
        journal_entry = JournalEntry.objects.get(
            business=self.invoice.business,
            reference=f"PAYMENT-{payment.payment_id}"
)
        self.assertEqual(journal_entry.status, 'POSTED')
        self.assertEqual(journal_entry.lines.count(), 2)
        journal_lines = journal_entry.lines.all()
        total_debit = sum(line.debit for line in journal_lines)
        total_credit = sum(line.credit for line in journal_lines)
        self.assertEqual(total_debit, total_credit)

    def test_payment_service_rejects_invalid_status(self):
        payment_response = self.create_payment(
            "PAY-INVALID-STATUS",
            "10000.00",
            "PENDING"
        )

        payment_id = payment_response.data['id']
        payment = Payment.objects.get(pk=payment_id)

        with self.assertRaises(DjangoValidationError):
            process_payment_result(payment.payment_id, 'PENDING')

        payment.refresh_from_db()

        self.assertEqual(payment.status, 'PENDING')
            
    def test_payment_service_rejects_unknown_payment_id(self):
        with self.assertRaises(Payment.DoesNotExist):
            process_payment_result(
                "PAY-DOES-NOT-EXIST",
                "SUCCESS"
            )
    def test_successful_payment_id_cannot_be_changed(self):
        payment_response = self.create_payment(
            "PAY-IMMUTABLE-TEST",
            "10000.00",
            "PENDING"
        )

        payment_id = payment_response.data['id']

        Payment.objects.filter(pk=payment_id).update(
            status='SUCCESS'
        )

        response = self.client.patch(
            f"/api/payments/{payment_id}/",
            {"payment_id": "PAY-CHANGED-TEST"},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

        payment = Payment.objects.get(pk=payment_id)
        self.assertEqual(payment.payment_id, "PAY-IMMUTABLE-TEST")
        self.assertEqual(payment.status, "SUCCESS")
            
    def test_successful_payment_method_cannot_be_changed(self):
        payment_response = self.create_payment(
            "PAY-METHOD-IMMUTABLE",
            "10000.00",
            "PENDING"
        )

        payment_id = payment_response.data['id']

        Payment.objects.filter(pk=payment_id).update(
            status='SUCCESS'
        )

        payment = Payment.objects.get(pk=payment_id)
        original_method = payment.payment_method

        new_method = 'CARD' if original_method != 'CARD' else 'UPI'

        response = self.client.patch(
            f"/api/payments/{payment_id}/",
            {"payment_method": new_method},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

        payment.refresh_from_db()
        self.assertEqual(payment.payment_method, original_method)
            
    def test_payment_service_rejects_overpayment(self):

        # Create an existing successful payment.
        Payment.objects.create(
            invoice=self.invoice,
            payment_id="PAY-EXISTING-7000",
            amount=Decimal("7000.00"),
            payment_method="UPI",
            status="SUCCESS"
        )

        # Create another pending payment directly.
        payment = Payment.objects.create(
            invoice=self.invoice,
            payment_id="PAY-EXTRA-4000",
            amount=Decimal("4000.00"),
            payment_method="UPI",
            status="PENDING"
        )

        # The service must reject this payment.
        with self.assertRaises(DjangoValidationError):
            process_payment_result(
                payment.payment_id,
                'SUCCESS'
            )

        # Verify the payment remains pending.
        payment.refresh_from_db()

        self.assertEqual(
            payment.status,
            'PENDING'
        )

        # Verify no payment journal entry was created.
        self.assertFalse(
            JournalEntry.objects.filter(
                business=self.invoice.business,
                reference=f"PAYMENT-{payment.payment_id}"
            ).exists()
        )
class BusinessSecurityTests(APITestCase):

    def setUp(self):
        self.user_a = User.objects.create_user(
            username="security_user_a",
            password="TestPass123!"
        )

        self.user_b = User.objects.create_user(
            username="security_user_b",
            password="TestPass123!"
        )

        self.business_a = Business.objects.create(
            owner=self.user_a,
            name="User A Business",
            email="usera@example.com"
        )

        self.business_b = Business.objects.create(
            owner=self.user_b,
            name="User B Business",
            email="userb@example.com"
        )

    def test_user_can_only_see_own_businesses(self):
        self.client.force_authenticate(user=self.user_a)

        response = self.client.get("/api/businesses/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        business_names = [
            business["name"] for business in response.data
        ]

        self.assertIn("User A Business", business_names)
        self.assertNotIn("User B Business", business_names)
    
    def test_user_cannot_access_another_users_business(self):
        self.client.force_authenticate(user=self.user_a)

        response = self.client.get(
            f"/api/businesses/{self.business_b.id}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )
    
    def test_user_cannot_create_business_for_another_user(self):
        self.client.force_authenticate(user=self.user_a)

        response = self.client.post(
            "/api/businesses/",
            {
                "owner": self.user_b.id,
                "name": "Unauthorized Business",
                "email": "unauthorized@example.com"
            },
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        created_business = Business.objects.get(
            name="Unauthorized Business"
        )

        self.assertEqual(
            created_business.owner,
            self.user_a
        )
    
    def test_user_can_only_see_own_business_customers(self):
        customer_a = Customer.objects.create(
            business=self.business_a,
            name="Customer A",
            email="customera@example.com"
        )

        Customer.objects.create(
            business=self.business_b,
            name="Customer B",
            email="customerb@example.com"
        )

        self.client.force_authenticate(user=self.user_a)

        response = self.client.get("/api/customers/")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        customer_names = [
            customer["name"] for customer in response.data
        ]

        self.assertIn("Customer A", customer_names)
        self.assertNotIn("Customer B", customer_names)

    def test_user_cannot_access_another_users_customer(self):
        customer_b = Customer.objects.create(
            business=self.business_b,
            name="Private Customer B",
            email="privateb@example.com"
        )

        self.client.force_authenticate(user=self.user_a)

        response = self.client.get(
            f"/api/customers/{customer_b.id}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )
    
    def test_user_can_only_see_own_business_invoices(self):
        from datetime import date, timedelta

        customer_a = Customer.objects.create(
            business=self.business_a,
            name="Invoice Customer A",
            email="invoicea@example.com"
        )

        customer_b = Customer.objects.create(
            business=self.business_b,
            name="Invoice Customer B",
            email="invoiceb@example.com"
        )

        Invoice.objects.create(
            business=self.business_a,
            customer=customer_a,
            invoice_number="SEC-INV-A",
            amount="5000.00",
            due_date=date.today() + timedelta(days=10)
        )

        Invoice.objects.create(
            business=self.business_b,
            customer=customer_b,
            invoice_number="SEC-INV-B",
            amount="7000.00",
            due_date=date.today() + timedelta(days=10)
        )

        self.client.force_authenticate(user=self.user_a)

        response = self.client.get("/api/invoices/")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        invoice_numbers = [
            invoice["invoice_number"] for invoice in response.data
        ]

        self.assertIn("SEC-INV-A", invoice_numbers)
        self.assertNotIn("SEC-INV-B", invoice_numbers)

    def test_user_cannot_access_another_users_invoice(self):
        from datetime import date, timedelta

        customer_b = Customer.objects.create(
            business=self.business_b,
            name="Private Invoice Customer",
            email="privateinvoice@example.com"
        )

        invoice_b = Invoice.objects.create(
            business=self.business_b,
            customer=customer_b,
            invoice_number="SEC-INV-PRIVATE",
            amount="8000.00",
            due_date=date.today() + timedelta(days=10)
        )

        self.client.force_authenticate(user=self.user_a)

        response = self.client.get(
            f"/api/invoices/{invoice_b.id}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

    def test_user_can_only_see_own_business_payments(self):
        from datetime import date, timedelta

        customer_b = Customer.objects.create(
            business=self.business_b,
            name="Payment Customer B",
            email="paymentb@example.com"
        )

        invoice_b = Invoice.objects.create(
            business=self.business_b,
            customer=customer_b,
            invoice_number="SEC-PAY-INV-B",
            amount="9000.00",
            due_date=date.today() + timedelta(days=10)
        )

        Payment.objects.create(
            invoice=invoice_b,
            payment_id="SEC-PAY-B",
            amount="3000.00",
            payment_method="UPI",
            status="SUCCESS"
        )

        self.client.force_authenticate(user=self.user_a)

        response = self.client.get("/api/payments/")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        payment_ids = [
            payment["payment_id"] for payment in response.data
        ]

        self.assertNotIn("SEC-PAY-B", payment_ids)

    def test_user_cannot_access_another_users_payment(self):
        from datetime import date, timedelta

        customer_b = Customer.objects.create(
            business=self.business_b,
            name="Private Payment Customer",
            email="privatepayment@example.com"
        )

        invoice_b = Invoice.objects.create(
            business=self.business_b,
            customer=customer_b,
            invoice_number="SEC-PRIVATE-PAY-INV",
            amount="9000.00",
            due_date=date.today() + timedelta(days=10)
        )

        payment_b = Payment.objects.create(
            invoice=invoice_b,
            payment_id="SEC-PRIVATE-PAY",
            amount="3000.00",
            payment_method="UPI",
            status="SUCCESS"
        )

        self.client.force_authenticate(user=self.user_a)

        response = self.client.get(
            f"/api/payments/{payment_b.id}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )
    
    def test_user_cannot_create_customer_for_another_users_business(self):
        self.client.force_authenticate(user=self.user_a)

        response = self.client.post(
            "/api/customers/",
            {
                "business": self.business_b.id,
                "name": "Unauthorized Customer",
                "email": "unauthorizedcustomer@example.com"
            },
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.assertFalse(
            Customer.objects.filter(
                name="Unauthorized Customer"
            ).exists()
        )
    
    def test_user_cannot_create_invoice_for_another_users_business(self):
        from datetime import date, timedelta

        customer_b = Customer.objects.create(
            business=self.business_b,
            name="Private Invoice Customer",
            email="privateinvoice@example.com"
        )

        self.client.force_authenticate(user=self.user_a)

        response = self.client.post(
            "/api/invoices/",
            {
                "business": self.business_b.id,
                "customer": customer_b.id,
                "invoice_number": "UNAUTHORIZED-INV-001",
                "amount": "5000.00",
                "due_date": str(date.today() + timedelta(days=10))
            },
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.assertFalse(
            Invoice.objects.filter(
                invoice_number="UNAUTHORIZED-INV-001"
            ).exists()
        )
    
    def test_user_cannot_create_payment_for_another_users_invoice(self):
        from datetime import date, timedelta

        customer_b = Customer.objects.create(
            business=self.business_b,
            name="Private Payment Customer",
            email="privatepayment@example.com"
        )

        invoice_b = Invoice.objects.create(
            business=self.business_b,
            customer=customer_b,
            invoice_number="UNAUTHORIZED-PAY-INV",
            amount="10000.00",
            due_date=date.today() + timedelta(days=10)
        )

        self.client.force_authenticate(user=self.user_a)

        response = self.client.post(
            "/api/payments/",
            {
                "invoice": invoice_b.id,
                "payment_id": "UNAUTHORIZED-PAY-001",
                "amount": "3000.00",
                "payment_method": "UPI",
                "status": "SUCCESS"
            },
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.assertFalse(
            Payment.objects.filter(
                payment_id="UNAUTHORIZED-PAY-001"
            ).exists()
        )
    
    def test_user_cannot_update_another_users_business(self):
        self.client.force_authenticate(user=self.user_a)

        response = self.client.patch(
            f"/api/businesses/{self.business_b.id}/",
            {"name": "Hacked Business"},
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        self.business_b.refresh_from_db()

        self.assertEqual(
            self.business_b.name,
            "User B Business"
        )
    
    def test_user_cannot_update_another_users_customer(self):
        customer_b = Customer.objects.create(
            business=self.business_b,
            name="Original Customer B",
            email="originalb@example.com"
        )

        self.client.force_authenticate(user=self.user_a)

        response = self.client.patch(
            f"/api/customers/{customer_b.id}/",
            {"name": "Hacked Customer"},
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        customer_b.refresh_from_db()

        self.assertEqual(
            customer_b.name,
            "Original Customer B"
        )
    
    def test_user_cannot_update_another_users_customer(self):
        customer_b = Customer.objects.create(
        business=self.business_b,
        name="Original Customer B",
        email="originalb@example.com"
    )
        self.client.force_authenticate(user=self.user_a)
        response = self.client.patch(
        f"/api/customers/{customer_b.id}/",
        {"name": "Hacked Customer"},
        format="json"
    )
        self.assertEqual(
        response.status_code,
        status.HTTP_404_NOT_FOUND
    )
        customer_b.refresh_from_db()
        self.assertEqual(
        customer_b.name,
        "Original Customer B"
    )
    
    def test_user_cannot_update_another_users_invoice(self):
        from datetime import date, timedelta

        customer_b = Customer.objects.create(
            business=self.business_b,
            name="Invoice Customer B",
            email="invoicecustomerb@example.com"
        )

        invoice_b = Invoice.objects.create(
            business=self.business_b,
            customer=customer_b,
            invoice_number="SEC-UPDATE-INV-B",
            amount="8000.00",
            due_date=date.today() + timedelta(days=10)
        )

        self.client.force_authenticate(user=self.user_a)

        response = self.client.patch(
            f"/api/invoices/{invoice_b.id}/",
            {"amount": "1000.00"},
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        invoice_b.refresh_from_db()

        self.assertEqual(invoice_b.amount, 8000)
    
    def test_user_cannot_update_another_users_payment(self):
        from datetime import date, timedelta

        customer_b = Customer.objects.create(
            business=self.business_b,
            name="Payment Customer B",
            email="paymentcustomerb@example.com"
        )

        invoice_b = Invoice.objects.create(
            business=self.business_b,
            customer=customer_b,
            invoice_number="SEC-UPDATE-PAY-INV",
            amount="10000.00",
            due_date=date.today() + timedelta(days=10)
        )

        payment_b = Payment.objects.create(
            invoice=invoice_b,
            payment_id="SEC-UPDATE-PAY",
            amount="3000.00",
            payment_method="UPI",
            status="SUCCESS"
        )

        self.client.force_authenticate(user=self.user_a)

        response = self.client.patch(
            f"/api/payments/{payment_b.id}/",
            {"amount": "1000.00"},
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        payment_b.refresh_from_db()

        self.assertEqual(payment_b.amount, 3000)
    
    def test_user_cannot_delete_another_users_business(self):
        self.client.force_authenticate(user=self.user_a)

        response = self.client.delete(
            f"/api/businesses/{self.business_b.id}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        self.assertTrue(
            Business.objects.filter(id=self.business_b.id).exists()
        )
    
    def test_user_cannot_delete_another_users_customer(self):
        customer_b = Customer.objects.create(
            business=self.business_b,
            name="Delete Customer B",
            email="deletecustomerb@example.com"
        )

        self.client.force_authenticate(user=self.user_a)

        response = self.client.delete(
            f"/api/customers/{customer_b.id}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        self.assertTrue(
            Customer.objects.filter(id=customer_b.id).exists()
        )
    
    def test_user_cannot_delete_another_users_invoice(self):
        from datetime import date, timedelta

        customer_b = Customer.objects.create(
            business=self.business_b,
            name="Delete Invoice Customer B",
            email="deleteinvoicecustomerb@example.com"
        )

        invoice_b = Invoice.objects.create(
            business=self.business_b,
            customer=customer_b,
            invoice_number="SEC-DELETE-INV",
            amount="10000.00",
            due_date=date.today() + timedelta(days=10)
        )

        self.client.force_authenticate(user=self.user_a)

        response = self.client.delete(
            f"/api/invoices/{invoice_b.id}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        self.assertTrue(
            Invoice.objects.filter(id=invoice_b.id).exists()
        )
    
    def test_user_cannot_delete_another_users_payment(self):
        from datetime import date, timedelta

        customer_b = Customer.objects.create(
            business=self.business_b,
            name="Delete Payment Customer B",
            email="deletepaymentcustomerb@example.com"
        )

        invoice_b = Invoice.objects.create(
            business=self.business_b,
            customer=customer_b,
            invoice_number="SEC-DELETE-PAY-INV",
            amount="10000.00",
            due_date=date.today() + timedelta(days=10)
        )

        payment_b = Payment.objects.create(
            invoice=invoice_b,
            payment_id="SEC-DELETE-PAY",
            amount="3000.00",
            payment_method="UPI",
            status="SUCCESS"
        )

        self.client.force_authenticate(user=self.user_a)

        response = self.client.delete(
            f"/api/payments/{payment_b.id}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        self.assertTrue(
            Payment.objects.filter(id=payment_b.id).exists()
        )
    
    def test_user_cannot_mark_payment_successful_directly(self):
        from datetime import date, timedelta

        customer = Customer.objects.create(
            business=self.business_a,
            name="Payment Security Customer",
            email="paymentsecurity@example.com"
        )

        invoice = Invoice.objects.create(
            business=self.business_a,
            customer=customer,
            invoice_number="SEC-STATUS-001",
            amount="10000.00",
            due_date=date.today() + timedelta(days=10)
        )

        self.client.force_authenticate(user=self.user_a)

        response = self.client.post(
            "/api/payments/",
            {
                "invoice": invoice.id,
                "payment_id": "SEC-STATUS-001",
                "amount": "10000.00",
                "payment_method": "UPI",
                "status": "SUCCESS"
            },
            format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        payment = Payment.objects.get(
            payment_id="SEC-STATUS-001"
        )

        self.assertEqual(payment.status, "PENDING")
class AuthenticationSecurityTests(APITestCase):

    def test_unauthenticated_user_cannot_access_businesses(self):
        response = self.client.get("/api/businesses/")

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )
    
    def test_user_can_obtain_jwt_tokens(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()

        User.objects.create_user(
            username="jwtuser",
            password="TestPassword123!"
        )

        response = self.client.post(
            "/api/token/",
            {
                "username": "jwtuser",
                "password": "TestPassword123!"
            },
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
    
    def test_user_cannot_obtain_jwt_tokens_with_wrong_password(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()

        User.objects.create_user(
            username="wrongpassuser",
            password="CorrectPassword123!"
        )

        response = self.client.post(
            "/api/token/",
            {
                "username": "wrongpassuser",
                "password": "WrongPassword123!"
            },
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )
    
    def test_user_can_access_api_with_valid_access_token(self):
        from django.contrib.auth import get_user_model
        from rest_framework_simplejwt.tokens import RefreshToken

        User = get_user_model()

        user = User.objects.create_user(
            username="accessuser",
            password="TestPassword123!"
        )

        refresh = RefreshToken.for_user(user)
        access_token = str(refresh.access_token)

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {access_token}"
        )

        response = self.client.get("/api/businesses/")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )
    
    def test_user_can_refresh_access_token(self):
        from django.contrib.auth import get_user_model
        from rest_framework_simplejwt.tokens import RefreshToken

        User = get_user_model()

        user = User.objects.create_user(
            username="refreshuser",
            password="TestPassword123!"
        )

        refresh = RefreshToken.for_user(user)

        response = self.client.post(
            "/api/token/refresh/",
            {
                "refresh": str(refresh)
            },
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertIn("access", response.data)
    
    def test_invalid_refresh_token_is_rejected(self):
        response = self.client.post(
            "/api/token/refresh/",
            {
                "refresh": "invalid.refresh.token"
            },
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )

class PaymentConcurrencyTests(TransactionTestCase):

    def setUp(self):
        from datetime import date, timedelta

        self.user = User.objects.create_user(
            username="concurrency_test_user",
            password="TestPass123!"
        )

        self.business = Business.objects.create(
            owner=self.user,
            name="Concurrency Test Business",
            email="concurrency@example.com"
        )

        self.customer = Customer.objects.create(
            business=self.business,
            name="Concurrency Customer",
            email="concurrency_customer@example.com"
        )

        self.invoice = Invoice.objects.create(
            business=self.business,
            customer=self.customer,
            invoice_number="CONC-TEST-001",
            amount="10000.00",
            due_date=date.today() + timedelta(days=10)
        )

    def test_simultaneous_payments_cannot_overpay_invoice(self):
        barrier = Barrier(2)

        def send_payment(payment_id):
            close_old_connections()

            try:
                user = User.objects.get(pk=self.user.pk)

                client = APIClient()
                client.force_authenticate(user=user)

                barrier.wait(timeout=15)

                response = client.post(
                    "/api/payments/",
                    {
                        "invoice": self.invoice.pk,
                        "payment_id": payment_id,
                        "amount": "7000.00",
                        "payment_method": "UPI"
                    },
                    format="json"
                )

                return response

            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(
                    send_payment,
                    "CONC-PAY-001"
                ),
                executor.submit(
                    send_payment,
                    "CONC-PAY-002"
                )
            ]

            responses = [future.result() for future in futures]

        response_codes = sorted(
            response.status_code for response in responses
        )

        self.assertEqual(
            response_codes,
            [
                status.HTTP_201_CREATED,
                status.HTTP_400_BAD_REQUEST
            ]
        )

        payments = Payment.objects.filter(
            invoice=self.invoice
        )

        accepted_total = sum(
            payments.values_list("amount", flat=True)
        )

        self.assertEqual(payments.count(), 1)

        self.assertLessEqual(
            accepted_total,
            Decimal("10000.00")
        )
class LedgerServiceTests(TransactionTestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="ledger_user",
            password="TestPass123!"
        )

        self.business = Business.objects.create(
            owner=self.user,
            name="Ledger Business",
            email="ledger@example.com"
        )

        self.receivable_account = Account.objects.create(
            business=self.business,
            name="Accounts Receivable",
            account_type="ASSET",
            account_code="1000"
        )

        self.revenue_account = Account.objects.create(
            business=self.business,
            name="Sales Revenue",
            account_type="REVENUE",
            account_code="4000"
        )

    def create_journal_entry(self):
        return JournalEntry.objects.create(
            business=self.business,
            description="Test invoice entry"
        )

    def test_balanced_entry_can_be_posted(self):

        entry = self.create_journal_entry()

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.receivable_account,
            debit=Decimal("10000.00"),
            credit=Decimal("0.00")
        )

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.revenue_account,
            debit=Decimal("0.00"),
            credit=Decimal("10000.00")
        )

        posted_entry = post_journal_entry(entry.pk)

        self.assertEqual(posted_entry.status, "POSTED")

    def test_unbalanced_entry_cannot_be_posted(self):

        entry = self.create_journal_entry()

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.receivable_account,
            debit=Decimal("10000.00"),
            credit=Decimal("0.00")
        )

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.revenue_account,
            debit=Decimal("0.00"),
            credit=Decimal("8000.00")
        )

        with self.assertRaises(DjangoValidationError):
            post_journal_entry(entry.pk)

        entry.refresh_from_db()

        self.assertEqual(entry.status, "DRAFT")

    def test_entry_without_two_lines_cannot_be_posted(self):

        entry = self.create_journal_entry()

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.receivable_account,
            debit=Decimal("10000.00"),
            credit=Decimal("0.00")
        )

        with self.assertRaises(DjangoValidationError):
            post_journal_entry(entry.pk)

        entry.refresh_from_db()

        self.assertEqual(entry.status, "DRAFT")

    def test_already_posted_entry_cannot_be_posted_again(self):

        entry = self.create_journal_entry()

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.receivable_account,
            debit=Decimal("10000.00"),
            credit=Decimal("0.00")
        )

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.revenue_account,
            debit=Decimal("0.00"),
            credit=Decimal("10000.00")
        )

        post_journal_entry(entry.pk)

        with self.assertRaises(DjangoValidationError):
            post_journal_entry(entry.pk)
            
    
    
    def test_journal_entry_cannot_use_another_business_account(self):

        other_business = Business.objects.create(
            owner=self.user,
            name="Other Business",
            email="other@example.com"
        )

        other_account = Account.objects.create(
            business=other_business,
            name="Other Business Revenue",
            account_type="REVENUE",
            account_code="4000"
        )

        entry = self.create_journal_entry()

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.receivable_account,
            debit=Decimal("10000.00"),
            credit=Decimal("0.00")
        )

        with self.assertRaises(DjangoValidationError):
            JournalLine.objects.bulk_create([
                JournalLine(
                    journal_entry=entry,
                    account=other_account,
                    debit=Decimal("0.00"),
                    credit=Decimal("10000.00")
                )
            ])

        entry.refresh_from_db()

        self.assertEqual(entry.status, "DRAFT")
        self.assertEqual(entry.lines.count(), 1)


    def test_cannot_add_line_to_posted_entry(self):

        entry = self.create_journal_entry()

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.receivable_account,
            debit=Decimal("10000.00"),
            credit=Decimal("0.00")
        )

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.revenue_account,
            debit=Decimal("0.00"),
            credit=Decimal("10000.00")
        )

        post_journal_entry(entry.pk)

        with self.assertRaises(DjangoValidationError):
            JournalLine.objects.create(
                journal_entry=entry,
                account=self.receivable_account,
                debit=Decimal("500.00"),
                credit=Decimal("0.00")
            )

    def test_cannot_modify_line_of_posted_entry(self):

        entry = self.create_journal_entry()

        line = JournalLine.objects.create(
            journal_entry=entry,
            account=self.receivable_account,
            debit=Decimal("10000.00"),
            credit=Decimal("0.00")
        )

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.revenue_account,
            debit=Decimal("0.00"),
            credit=Decimal("10000.00")
        )

        post_journal_entry(entry.pk)

        line.debit = Decimal("9000.00")

        with self.assertRaises(DjangoValidationError):
            line.save()

    def test_cannot_delete_line_of_posted_entry(self):

        entry = self.create_journal_entry()

        line = JournalLine.objects.create(
            journal_entry=entry,
            account=self.receivable_account,
            debit=Decimal("10000.00"),
            credit=Decimal("0.00")
        )

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.revenue_account,
            debit=Decimal("0.00"),
            credit=Decimal("10000.00")
        )

        post_journal_entry(entry.pk)

        with self.assertRaises(DjangoValidationError):
            line.delete()
    def test_posted_journal_entry_cannot_be_modified(self):

        entry = self.create_journal_entry()

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.receivable_account,
            debit=Decimal("10000.00"),
            credit=Decimal("0.00")
        )

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.revenue_account,
            debit=Decimal("0.00"),
            credit=Decimal("10000.00")
        )

        post_journal_entry(entry.pk)

        entry.description = "Modified description"

        with self.assertRaises(DjangoValidationError):
            entry.save()

    def test_posted_journal_entry_cannot_be_deleted(self):

        entry = self.create_journal_entry()

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.receivable_account,
            debit=Decimal("10000.00"),
            credit=Decimal("0.00")
        )

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.revenue_account,
            debit=Decimal("0.00"),
            credit=Decimal("10000.00")
        )

        post_journal_entry(entry.pk)

        with self.assertRaises(DjangoValidationError):
            entry.delete()

    def test_draft_journal_entry_can_be_modified(self):

        entry = self.create_journal_entry()

        entry.description = "Updated draft description"
        entry.save()

        entry.refresh_from_db()

        self.assertEqual(
            entry.description,
            "Updated draft description"
        )

    def test_posted_journal_entry_cannot_be_bulk_updated(self):

        entry = self.create_journal_entry()

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.receivable_account,
            debit=Decimal("100.00"),
            credit=Decimal("0.00")
        )

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.revenue_account,
            debit=Decimal("0.00"),
            credit=Decimal("100.00")
        )

        post_journal_entry(entry.pk)

        with self.assertRaises(DjangoValidationError):
            JournalEntry.objects.filter(
                pk=entry.pk
            ).update(description="Changed description")

        entry.refresh_from_db()

        self.assertEqual(
            entry.description,
            "Test invoice entry"
        )
    
    def test_posted_journal_entry_cannot_be_bulk_deleted(self):

        entry = self.create_journal_entry()

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.receivable_account,
            debit=Decimal("100.00"),
            credit=Decimal("0.00")
        )

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.revenue_account,
            debit=Decimal("0.00"),
            credit=Decimal("100.00")
        )

        post_journal_entry(entry.pk)

        with self.assertRaises(DjangoValidationError):
            JournalEntry.objects.filter(
                pk=entry.pk
            ).delete()

        self.assertTrue(
            JournalEntry.objects.filter(pk=entry.pk).exists()
        )

    def test_posted_journal_lines_cannot_be_bulk_updated(self):

        entry = self.create_journal_entry()

        line = JournalLine.objects.create(
            journal_entry=entry,
            account=self.receivable_account,
            debit=Decimal("100.00"),
            credit=Decimal("0.00")
        )

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.revenue_account,
            debit=Decimal("0.00"),
            credit=Decimal("100.00")
        )

        post_journal_entry(entry.pk)

        with self.assertRaises(DjangoValidationError):
            JournalLine.objects.filter(
                pk=line.pk
            ).update(description="Changed line")

        line.refresh_from_db()

        self.assertNotEqual(
            line.description,
            "Changed line"
        )

    def test_posted_journal_lines_cannot_be_bulk_deleted(self):

        entry = self.create_journal_entry()

        line = JournalLine.objects.create(
            journal_entry=entry,
            account=self.receivable_account,
            debit=Decimal("100.00"),
            credit=Decimal("0.00")
        )

        JournalLine.objects.create(
            journal_entry=entry,
            account=self.revenue_account,
            debit=Decimal("0.00"),
            credit=Decimal("100.00")
        )

        post_journal_entry(entry.pk)

        with self.assertRaises(DjangoValidationError):
            JournalLine.objects.filter(
                pk=line.pk
            ).delete()

        self.assertTrue(
            JournalLine.objects.filter(pk=line.pk).exists()
        )
    def test_cannot_bulk_create_line_for_posted_entry(self):
        entry = self.create_journal_entry()
        JournalLine.objects.create(
        journal_entry=entry,
        account=self.receivable_account,
        debit=Decimal("100.00"),
        credit=Decimal("0.00")
    )
        JournalLine.objects.create(
        journal_entry=entry,
        account=self.revenue_account,
        debit=Decimal("0.00"),
        credit=Decimal("100.00")
    )
        post_journal_entry(entry.pk)
        with self.assertRaises(DjangoValidationError):
            JournalLine.objects.bulk_create([
            JournalLine(
                journal_entry=entry,
                account=self.receivable_account,
                debit=Decimal("50.00"),
                credit=Decimal("0.00")
            )
        ])

class InvoiceJournalEntryTests(APITestCase):

    def setUp(self):
        from datetime import date, timedelta

        self.user = User.objects.create_user(
            username="invoice_ledger_user",
            password="TestPass123!"
        )

        self.client.force_authenticate(user=self.user)

        self.business = Business.objects.create(
            owner=self.user,
            name="Invoice Ledger Business",
            email="invoiceledger@example.com"
        )

        self.customer = Customer.objects.create(
            business=self.business,
            name="Ledger Customer",
            email="ledgercustomer@example.com"
        )

        self.due_date = date.today() + timedelta(days=10)

    def test_creating_invoice_creates_posted_journal_entry(self):
        response = self.client.post(
            "/api/invoices/",
            {
                "business": self.business.id,
                "customer": self.customer.id,
                "invoice_number": "LEDGER-INV-001",
                "amount": "10000.00",
                "due_date": str(self.due_date)
            },
            format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        invoice = Invoice.objects.get(
            invoice_number="LEDGER-INV-001"
        )

        journal_entry = JournalEntry.objects.get(
            business=self.business,
            reference=f"INVOICE-{invoice.id}"
        )

        self.assertEqual(journal_entry.status, "POSTED")

        lines = journal_entry.lines.all()

        self.assertEqual(lines.count(), 2)

        total_debit = sum(line.debit for line in lines)
        total_credit = sum(line.credit for line in lines)

        self.assertEqual(total_debit, Decimal("10000.00"))
        self.assertEqual(total_credit, Decimal("10000.00"))

    def test_duplicate_invoice_journal_entry_is_prevented(self):
        from core.services.ledger_service import create_invoice_journal_entry

        invoice = Invoice.objects.create(
            business=self.business,
            customer=self.customer,
            invoice_number="LEDGER-INV-002",
            amount=Decimal("5000.00"),
            due_date=self.due_date
        )

        first_entry = create_invoice_journal_entry(invoice.id)
        second_entry = create_invoice_journal_entry(invoice.id)

        self.assertEqual(first_entry.id, second_entry.id)

        self.assertEqual(
            JournalEntry.objects.filter(
                business=self.business,
                reference=f"INVOICE-{invoice.id}"
            ).count(),
            1
        )

    def test_posted_invoice_cannot_be_modified(self):
        from core.services.ledger_service import create_invoice_journal_entry

        invoice = Invoice.objects.create(
            business=self.business,
            customer=self.customer,
            invoice_number="LEDGER-INV-003",
            amount=Decimal("3000.00"),
            due_date=self.due_date
        )

        create_invoice_journal_entry(invoice.id)

        response = self.client.patch(
            f"/api/invoices/{invoice.id}/",
            {"amount": "5000.00"},
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        invoice.refresh_from_db()

        self.assertEqual(invoice.amount, Decimal("3000.00"))



# Create your tests here.
