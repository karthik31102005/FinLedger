from django.contrib import admin
from .models import Business, Customer, Invoice, Payment
admin.site.register(Business)
admin.site.register(Customer)
admin.site.register(Invoice)
admin.site.register(Payment)
# Register your models here.
