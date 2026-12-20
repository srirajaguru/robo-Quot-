from django.apps import AppConfig
from django.db.models.signals import post_migrate


class QuotationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "quotations"

    def ready(self):
        from quotations.seed import seed_initial_data

        post_migrate.connect(seed_initial_data, sender=self)
