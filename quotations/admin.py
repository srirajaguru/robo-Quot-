from django.contrib import admin
from quotations.models import Category, Product, Quote, QuoteItem, SiteSetting

admin.site.register(SiteSetting)
admin.site.register(Category)
admin.site.register(Product)
admin.site.register(Quote)
admin.site.register(QuoteItem)
