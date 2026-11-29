from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum

from core.models import Invoice, Payment
from core.services.ledger_service import create_payment_journal_entry


@transaction.atomic
def process_payment_result(payment_id, new_status):

    # Only trusted payment results are accepted.
    if new_status not in ['SUCCESS', 'FAILED']:
        raise ValidationError(
            "Invalid payment status."
        )

    # Lock the payment to prevent concurrent modifications.
    payment = Payment.objects.select_for_update().get(
        payment_id=payment_id
    )

    # Handle duplicate confirmations safely.
    if payment.status == new_status:
        if new_status == 'SUCCESS':
            create_payment_journal_entry(payment_id)

        return payment

    # Only pending payments can receive a final result.
    if payment.status != 'PENDING':
        raise ValidationError(
            "Payment has already been finalized."
        )

    # Lock the associated invoice.
    invoice = Invoice.objects.select_for_update().get(
        pk=payment.invoice_id
    )
        # Prevent successful payments from exceeding
    # the remaining invoice balance.
    if new_status == 'SUCCESS':

        existing_paid_amount = invoice.payments.filter(
            status='SUCCESS'
        ).exclude(
            pk=payment.pk
        ).aggregate(
            total=Sum('amount')
        )['total'] or 0

        if existing_paid_amount + payment.amount > invoice.amount:
            raise ValidationError(
                "Payment exceeds the remaining invoice balance."
            )

    # Update payment status.
    payment.status = new_status
    payment.save(update_fields=['status'])

    # Create accounting entry only for successful payments.
    if new_status == 'SUCCESS':
        create_payment_journal_entry(payment_id)

    # Recalculate invoice status.
    invoice.update_status()

    return payment


    