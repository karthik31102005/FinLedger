
from django.contrib import admin
from .models import (
    Business,
    Customer,
    Invoice,
    Payment,
    Account,
    JournalEntry,
    JournalLine,
)

admin.site.register(Business)
admin.site.register(Customer)
admin.site.register(Invoice)
admin.site.register(Payment)
admin.site.register(Account)
admin.site.register(JournalEntry)
admin.site.register(JournalLine)
