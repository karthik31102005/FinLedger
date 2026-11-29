
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum

from core.models import Account, Invoice, JournalEntry, JournalLine


@transaction.atomic
def post_journal_entry(journal_entry_id):

    # Lock the journal entry to prevent concurrent posting.
    journal_entry = (
        JournalEntry.objects
        .select_for_update()
        .get(pk=journal_entry_id)
    )

    # Prevent an already posted entry from being posted again.
    if journal_entry.status == 'POSTED':
        raise ValidationError(
            "This journal entry has already been posted."
        )

    # An entry must contain at least two journal lines.
    if journal_entry.lines.count() < 2:
        raise ValidationError(
            "A journal entry must contain at least two lines."
        )

    # Ensure every journal line uses an account
    # belonging to the same business.
    invalid_account_exists = (
        journal_entry.lines
        .exclude(account__business_id=journal_entry.business_id)
        .exists()
    )

    if invalid_account_exists:
        raise ValidationError(
            "Journal entry cannot use accounts from another business."
        )

    # Get the total debit and credit amounts.
    totals = journal_entry.lines.aggregate(
        total_debit=Sum('debit'),
        total_credit=Sum('credit')
    )

    total_debit = totals['total_debit'] or 0
    total_credit = totals['total_credit'] or 0

    # Debit and credit totals must match.
    if total_debit != total_credit:
        raise ValidationError(
            "Journal entry is not balanced. Total debit must equal total credit."
        )

    # Mark the journal entry as posted.
    journal_entry.status = 'POSTED'
    journal_entry.save(update_fields=['status'])

    return journal_entry
@transaction.atomic
def create_invoice_journal_entry(invoice_id):

    invoice = Invoice.objects.select_for_update().get(
        pk=invoice_id
    )

    reference = f"INVOICE-{invoice.id}"

    # Prevent duplicate accounting entries
    existing_entry = JournalEntry.objects.filter(
        business=invoice.business,
        reference=reference
    ).first()

    if existing_entry:
        return existing_entry

    # Get or create Accounts Receivable
    receivable_account, _ = Account.objects.get_or_create(
        business=invoice.business,
        account_code='1100',
        defaults={
            'name': 'Accounts Receivable',
            'account_type': 'ASSET'
        }
    )

    # Get or create Sales Revenue
    revenue_account, _ = Account.objects.get_or_create(
        business=invoice.business,
        account_code='4000',
        defaults={
            'name': 'Sales Revenue',
            'account_type': 'REVENUE'
        }
    )

    # Create journal entry
    journal_entry = JournalEntry.objects.create(
        business=invoice.business,
        description=f"Invoice {invoice.invoice_number} issued",
        reference=reference
    )

    # Debit Accounts Receivable
    JournalLine.objects.create(
        journal_entry=journal_entry,
        account=receivable_account,
        debit=invoice.amount,
        credit=0
    )

    # Credit Sales Revenue
    JournalLine.objects.create(
        journal_entry=journal_entry,
        account=revenue_account,
        debit=0,
        credit=invoice.amount
    )

    # Post the journal entry
    post_journal_entry(journal_entry.id)

    return journal_entry

@transaction.atomic
def create_payment_journal_entry(payment_id):

    from core.models import Payment

    payment = Payment.objects.select_for_update().select_related(
        'invoice',
        'invoice__business'
    ).get(payment_id=payment_id)

    if payment.status != 'SUCCESS':
        raise ValidationError(
            "Only successful payments can create journal entries."
        )

    reference = f"PAYMENT-{payment.payment_id}"

    existing_entry = JournalEntry.objects.filter(
        business=payment.invoice.business,
        reference=reference
    ).first()

    if existing_entry:
        return existing_entry

    # Get or create Cash / Bank account.
    cash_account, _ = Account.objects.get_or_create(
        business=payment.invoice.business,
        account_code='1000',
        defaults={
            'name': 'Cash and Bank',
            'account_type': 'ASSET'
        }
    )

    # Get or create Accounts Receivable.
    receivable_account, _ = Account.objects.get_or_create(
        business=payment.invoice.business,
        account_code='1100',
        defaults={
            'name': 'Accounts Receivable',
            'account_type': 'ASSET'
        }
    )

    journal_entry = JournalEntry.objects.create(
        business=payment.invoice.business,
        description=f"Payment received: {payment.payment_id}",
        reference=reference
    )

    # Debit Cash / Bank.
    JournalLine.objects.create(
        journal_entry=journal_entry,
        account=cash_account,
        debit=payment.amount,
        credit=0
    )

    # Credit Accounts Receivable.
    JournalLine.objects.create(
        journal_entry=journal_entry,
        account=receivable_account,
        debit=0,
        credit=payment.amount
    )

    post_journal_entry(journal_entry.id)

    return journal_entry
