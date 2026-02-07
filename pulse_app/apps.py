from django.apps import AppConfig


class PulseAppConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'pulse_app'

    def ready(self):
        import pulse_app.signals  # Import signals when app is ready
    #    pass