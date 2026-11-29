
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError
from django.db import transaction

from .models import Business, Customer, Invoice, Payment
from .serializers import (
    BusinessSerializer,
    CustomerSerializer,
    InvoiceSerializer,
    PaymentSerializer,
)


class BusinessViewSet(viewsets.ModelViewSet):
    serializer_class = BusinessSerializer

    def get_queryset(self):
     return Business.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class CustomerViewSet(viewsets.ModelViewSet):
    serializer_class = CustomerSerializer

    def get_queryset(self):
        return Customer.objects.filter(
            business__owner=self.request.user
        )


class InvoiceViewSet(viewsets.ModelViewSet):
    serializer_class = InvoiceSerializer

    def get_queryset(self):
        return Invoice.objects.filter(
            business__owner=self.request.user
        )


class PaymentViewSet(viewsets.ModelViewSet):
    serializer_class = PaymentSerializer

    def get_queryset(self):
        return Payment.objects.filter(
            invoice__business__owner=self.request.user
        )

    
    def perform_destroy(self, instance):
      with transaction.atomic():

        # Lock and reload the payment.
        payment = Payment.objects.select_for_update().get(
            pk=instance.pk
        )

        # Successful payments must not be deleted.
        if payment.status == 'SUCCESS':
            raise ValidationError(
                "Successful payments cannot be deleted."
            )

        # Lock the related invoice.
        invoice = Invoice.objects.select_for_update().get(
            pk=payment.invoice_id
        )

        # Delete the payment and recalculate invoice status.
        payment.delete()
        invoice.update_status()
# Create your views here.
