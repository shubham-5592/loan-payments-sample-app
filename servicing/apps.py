from django.apps import AppConfig


class ServicingConfig(AppConfig):
    name = 'servicing'
    
    def ready(self):
        """Import signals when app is ready."""
        import servicing.signals