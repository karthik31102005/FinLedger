from django.conf import settings
from django.db import models
from django.db import transaction
from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.utils import timezone
class Business(models.Model):
    owner = models.ForeignKey(
    settings.AUTH_USER_MODEL,
    on_delete=models.CASCADE,
    related_name='businesses'
)
    name = models.CharField(max_length=150)
    email = models.EmailField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name
class Customer(models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='customers')
    name = models.CharField(max_length=150)
    email = models.EmailField()
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return self.name

class Invoice(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('PAID', 'Paid'),
        ('OVERDUE', 'Overdue'),
    ]

    business = models.ForeignKey(
        Business, on_delete=models.CASCADE, related_name='invoices'
    )
    customer = models.ForeignKey(
        Customer, on_delete=models.CASCADE, related_name='invoices'
    )
    invoice_number = models.CharField(max_length=50, unique=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    due_date = models.DateField()
    status = models.CharField(
        max_length=10, choices=STATUS_CHOICES, default='PENDING'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def update_status(self):
        paid_amount = self.payments.filter(
            status='SUCCESS'
        ).aggregate(
            total=Sum('amount')
        )['total'] or 0

        if paid_amount >= self.amount:
            self.status = 'PAID'
        elif self.due_date < timezone.localdate():
            self.status = 'OVERDUE'
        else:
            self.status = 'PENDING'

        self.save(update_fields=['status'])

    def __str__(self):
        return self.invoice_number

class Payment(models.Model):

    PAYMENT_METHOD_CHOICES = [
        ('UPI', 'UPI'),
        ('CARD', 'Card'),
        ('BANK_TRANSFER', 'Bank Transfer'),
    ]

    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('SUCCESS', 'Successful'),
        ('FAILED', 'Failed'),
    ]

    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.CASCADE,
        related_name='payments'
    )

    payment_id = models.CharField(
        max_length=100,
        unique=True
    )

    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHOD_CHOICES
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='PENDING'
    )

    transaction_date = models.DateTimeField(
        auto_now_add=True
    )

    def __str__(self):
        return self.payment_id
class Account(models.Model):

    ACCOUNT_TYPE_CHOICES = [
        ('ASSET', 'Asset'),
        ('LIABILITY', 'Liability'),
        ('EQUITY', 'Equity'),
        ('REVENUE', 'Revenue'),
        ('EXPENSE', 'Expense'),
    ]

    business = models.ForeignKey(
        Business,
        on_delete=models.CASCADE,
        related_name='accounts'
    )

    name = models.CharField(max_length=100)

    account_type = models.CharField(
        max_length=20,
        choices=ACCOUNT_TYPE_CHOICES
    )

    account_code = models.CharField(max_length=20)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['business', 'account_code'],
                name='unique_account_code_per_business'
            )
        ]

    def __str__(self):
        return f"{self.account_code} - {self.name}"
class JournalEntryQuerySet(models.QuerySet):

    def update(self, **kwargs):
        if self.filter(status='POSTED').exists():
            raise ValidationError(
                "Posted journal entries cannot be modified."
            )

        return super().update(**kwargs)

    def delete(self):
        if self.filter(status='POSTED').exists():
            raise ValidationError(
                "Posted journal entries cannot be deleted."
            )

        return super().delete()


class JournalEntryQuerySet(models.QuerySet):

    def update(self, **kwargs):
        if self.filter(status='POSTED').exists():
            raise ValidationError(
                "Posted journal entries cannot be modified."
            )

        return super().update(**kwargs)

    def delete(self):
        if self.filter(status='POSTED').exists():
            raise ValidationError(
                "Posted journal entries cannot be deleted."
            )

        return super().delete()


class JournalEntry(models.Model):

    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('POSTED', 'Posted'),
    ]

    business = models.ForeignKey(
        Business,
        on_delete=models.CASCADE,
        related_name='journal_entries'
    )

    entry_date = models.DateField(default=timezone.localdate)

    description = models.CharField(max_length=255)

    reference = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default='DRAFT'
    )

    created_at = models.DateTimeField(auto_now_add=True)

    objects = JournalEntryQuerySet.as_manager()

    def save(self, *args, **kwargs):

        if self.pk:
            with transaction.atomic():

                old_entry = (
                    JournalEntry.objects
                    .select_for_update()
                    .get(pk=self.pk)
                )

                if old_entry.status == 'POSTED':
                    raise ValidationError(
                        "Posted journal entries cannot be modified."
                    )

                return super().save(*args, **kwargs)

        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):

        with transaction.atomic():

            entry = (
                JournalEntry.objects
                .select_for_update()
                .get(pk=self.pk)
            )

            if entry.status == 'POSTED':
                raise ValidationError(
                    "Posted journal entries cannot be deleted."
                )

            return super().delete(*args, **kwargs)

    def __str__(self):
        return f"Journal Entry #{self.pk} - {self.description}"
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['business', 'reference'],
                condition=models.Q(reference__isnull=False) & ~models.Q(reference=''),
                name='unique_business_journal_reference'
            )
        ]

class JournalLineQuerySet(models.QuerySet):

    def update(self, **kwargs):
        if self.filter(
            journal_entry__status='POSTED'
        ).exists():
            raise ValidationError(
                "Journal lines of posted entries cannot be modified."
            )

        return super().update(**kwargs)

    def delete(self):
        if self.filter(
            journal_entry__status='POSTED'
        ).exists():
            raise ValidationError(
                "Journal lines of posted entries cannot be deleted."
            )

        return super().delete()

    def bulk_create(self, objs, *args, **kwargs):

        objs = list(objs)

        if not objs:
            return super().bulk_create(objs, *args, **kwargs)

        if kwargs.get('update_conflicts'):
            raise ValidationError(
                "Bulk upserts are not allowed for journal lines."
            )

        with transaction.atomic():

            entry_ids = {
                obj.journal_entry_id for obj in objs
            }

            entries = {
                entry.pk: entry
                for entry in JournalEntry.objects
                .select_for_update()
                .filter(pk__in=sorted(entry_ids))
                .order_by('pk')
            }

            if len(entries) != len(entry_ids):
                raise ValidationError(
                    "Invalid journal entry."
                )

            for entry in entries.values():
                if entry.status == 'POSTED':
                    raise ValidationError(
                        "Journal lines cannot be added to posted entries."
                    )

            account_ids = {
                obj.account_id for obj in objs
            }

            accounts = Account.objects.in_bulk(account_ids)

            for obj in objs:

                entry = entries[obj.journal_entry_id]
                account = accounts.get(obj.account_id)

                if account is None:
                    raise ValidationError(
                        "Invalid account."
                    )

                if account.business_id != entry.business_id:
                    raise ValidationError(
                        "Account must belong to the same business as the journal entry."
                    )

            return super().bulk_create(
                objs,
                *args,
                **kwargs
            )



class JournalLine(models.Model):

    journal_entry = models.ForeignKey(
        JournalEntry,
        on_delete=models.PROTECT,
        related_name='lines'
    )




    account = models.ForeignKey(
        Account,
        on_delete=models.PROTECT,
        related_name='journal_lines'
    )

    debit = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    credit = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    description = models.CharField(
        max_length=255,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    objects = JournalLineQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(debit__gt=0, credit=0)
                    | models.Q(credit__gt=0, debit=0)
                ),
                name='valid_journal_line_amount'
            )
        ]

    def save(self, *args, **kwargs):

        with transaction.atomic():

            entry_ids = {self.journal_entry_id}

            if self.pk:
                old_line = JournalLine.objects.filter(
                    pk=self.pk
                ).first()

                if old_line:
                    entry_ids.add(old_line.journal_entry_id)

            entries = {
                entry.pk: entry
                for entry in JournalEntry.objects
                .select_for_update()
                .filter(pk__in=sorted(entry_ids))
                .order_by('pk')
            }

            for entry in entries.values():
                if entry.status == 'POSTED':
                    raise ValidationError(
                        "Journal lines of posted entries cannot be modified."
                    )

            entry = entries[self.journal_entry_id]

            if self.account.business_id != entry.business_id:
                raise ValidationError(
                    "Account must belong to the same business as the journal entry."
                )

            super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):

        with transaction.atomic():

            entry = (
                JournalEntry.objects
                .select_for_update()
                .get(pk=self.journal_entry_id)
            )

            if entry.status == 'POSTED':
                raise ValidationError(
                    "Journal lines of posted entries cannot be deleted."
                )

            return super().delete(*args, **kwargs)

    def __str__(self):
        return f"{self.account.name} - {self.journal_entry_id}"

