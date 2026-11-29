
from rest_framework import serializers
from django.db import transaction
from django.db.models import Sum

from .models import Business, Customer, Invoice, Payment


class BusinessSerializer(serializers.ModelSerializer):

    class Meta:
        model = Business
        fields = '__all__'
        read_only_fields = ['owner', 'created_at']


class CustomerSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        request = self.context.get('request')

        if request and request.user.is_authenticated:
            self.fields['business'].queryset = Business.objects.filter(
                owner=request.user
            )

    class Meta:
        model = Customer
        fields = '__all__'
        read_only_fields = ['created_at']


class InvoiceSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        request = self.context.get('request')

        if request and request.user.is_authenticated:
            self.fields['business'].queryset = Business.objects.filter(
                owner=request.user
            )

            self.fields['customer'].queryset = Customer.objects.filter(
                business__owner=request.user
            )

    def validate(self, attrs):
        business = attrs.get(
            'business',
            self.instance.business if self.instance else None
        )

        customer = attrs.get(
            'customer',
            self.instance.customer if self.instance else None
        )

        if business and customer and customer.business_id != business.id:
            raise serializers.ValidationError({
                'customer': 'This customer does not belong to the selected business.'
            })

        return attrs

    def create(self, validated_data):
       from django.db import transaction
       from core.services.ledger_service import create_invoice_journal_entry

       with transaction.atomic():
         invoice = Invoice.objects.create(**validated_data)
         invoice.update_status()

         create_invoice_journal_entry(invoice.id)

         return invoice
    def update(self, instance, validated_data):

        from core.models import JournalEntry
        from rest_framework.exceptions import ValidationError

        reference = f"INVOICE-{instance.id}"

        posted_entry_exists = JournalEntry.objects.filter(
        business=instance.business,
        reference=reference,
        status="POSTED"
    ).exists()

        if posted_entry_exists:
          raise ValidationError(
            "This invoice cannot be modified because its journal entry has already been posted."
        )

        invoice = super().update(instance, validated_data)
        invoice.update_status()

        return invoice
    class Meta:
        model = Invoice
        fields = '__all__'
        read_only_fields = ['status', 'created_at']


class PaymentSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        request = self.context.get('request')

        if request and request.user.is_authenticated:
            self.fields['invoice'].queryset = Invoice.objects.filter(
                business__owner=request.user
            )

    def validate_payment_id(self, value):
        existing_payments = Payment.objects.filter(
            payment_id=value
        )

        if self.instance:
            existing_payments = existing_payments.exclude(
                pk=self.instance.pk
            )

        if existing_payments.exists():
            raise serializers.ValidationError(
                "This payment ID already exists."
            )

        return value

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError(
                "Payment amount must be greater than zero."
            )

        return value
    def validate(self, attrs):

        if self.instance and self.instance.status == 'SUCCESS':

            new_amount = attrs.get(
                'amount',
                self.instance.amount
            )

            new_invoice = attrs.get(
                'invoice',
                self.instance.invoice
            )

            if (
                new_amount != self.instance.amount
                or new_invoice.pk != self.instance.invoice_id
            ):
                raise serializers.ValidationError(
                    "Successful payments cannot be modified."
                )

        invoice = attrs.get(
            'invoice',
            self.instance.invoice if self.instance else None
        )

        amount = attrs.get(
            'amount',
            self.instance.amount if self.instance else None
        )

        status = attrs.get(
            'status',
            self.instance.status if self.instance else 'PENDING'
        )

        if invoice and amount is not None and status != 'FAILED':

            existing_payments = Payment.objects.filter(
                invoice=invoice
            ).exclude(status='FAILED')

            if self.instance:
                existing_payments = existing_payments.exclude(
                    pk=self.instance.pk
                )

            existing_total = existing_payments.aggregate(
                total=Sum('amount')
            )['total'] or 0

            if existing_total + amount > invoice.amount:
                raise serializers.ValidationError({
                    'amount': 'Payment amount exceeds the remaining invoice balance.'
                })

        return attrs

    
    def create(self, validated_data):
        with transaction.atomic():

            # Lock the invoice row until this transaction completes.
            invoice = Invoice.objects.select_for_update().get(
                pk=validated_data['invoice'].pk
            )

            amount = validated_data['amount']

            # Recheck the balance after acquiring the invoice lock.
            existing_total = invoice.payments.exclude(
                status='FAILED'
            ).aggregate(
                total=Sum('amount')
            )['total'] or 0

            if existing_total + amount > invoice.amount:
                raise serializers.ValidationError({
                    'amount': 'Payment amount exceeds the remaining invoice balance.'
                })

            # Use the locked invoice instance.
            validated_data['invoice'] = invoice

            payment = Payment.objects.create(**validated_data)

            invoice.update_status()

            return payment


   
    def update(self, instance, validated_data):
        with transaction.atomic():

            locked_payment = Payment.objects.select_for_update().get(
                pk=instance.pk
            )

            old_invoice_id = locked_payment.invoice_id

            requested_invoice = validated_data.get(
                'invoice',
                locked_payment.invoice
            )

            # Protect successful payments.
                        # Protect successful payments.
            if locked_payment.status == 'SUCCESS':

                new_amount = validated_data.get(
                    'amount',
                    locked_payment.amount
                )

                new_payment_id = validated_data.get(
                    'payment_id',
                    locked_payment.payment_id
                )

                new_payment_method = validated_data.get(
                    'payment_method',
                    locked_payment.payment_method
                )

                if (
                    new_amount != locked_payment.amount
                    or requested_invoice.pk != locked_payment.invoice_id
                    or new_payment_id != locked_payment.payment_id
                    or new_payment_method != locked_payment.payment_method
                ):
                    raise serializers.ValidationError(
                        "Successful payments cannot be modified."
                    )

            # Lock invoices in a consistent order.
            invoice_ids = sorted({
                old_invoice_id,
                requested_invoice.pk
            })

            locked_invoices = {
                invoice.pk: invoice
                for invoice in Invoice.objects.select_for_update()
                .filter(pk__in=invoice_ids)
                .order_by('pk')
            }

            old_invoice = locked_invoices[old_invoice_id]
            new_invoice = locked_invoices[requested_invoice.pk]

            amount = validated_data.get(
                'amount',
                locked_payment.amount
            )

            # Recheck the invoice balance.
            if locked_payment.status != 'FAILED':

                existing_payments = new_invoice.payments.exclude(
                    status='FAILED'
                )

                if new_invoice.pk == old_invoice_id:
                    existing_payments = existing_payments.exclude(
                        pk=locked_payment.pk
                    )

                existing_total = existing_payments.aggregate(
                    total=Sum('amount')
                )['total'] or 0

                if existing_total + amount > new_invoice.amount:
                    raise serializers.ValidationError({
                        'amount': 'Payment amount exceeds the remaining invoice balance.'
                    })

            validated_data['invoice'] = new_invoice

            payment = super().update(
                locked_payment,
                validated_data
            )

            old_invoice.update_status()

            if new_invoice.pk != old_invoice.pk:
                new_invoice.update_status()

            return payment


    class Meta:
        model = Payment
        fields = '__all__'
        read_only_fields = ['status', 'transaction_date']



