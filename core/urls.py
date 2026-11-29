from rest_framework.routers import DefaultRouter
from .views import BusinessViewSet, CustomerViewSet, InvoiceViewSet, PaymentViewSet
router = DefaultRouter()

router.register('businesses', BusinessViewSet, basename='business')
router.register('customers', CustomerViewSet, basename='customer')
router.register('invoices', InvoiceViewSet, basename='invoice')
router.register('payments', PaymentViewSet, basename='payment')
urlpatterns = router.urls