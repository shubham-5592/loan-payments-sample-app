from .base import *

DEBUG = True
ALLOWED_HOSTS = ['localhost', '127.0.0.1']

# DRF with browsable API for development
REST_FRAMEWORK['DEFAULT_RENDERER_CLASSES'] = [
    'rest_framework.renderers.JSONRenderer',
    'rest_framework.renderers.BrowsableAPIRenderer',
]

# Relaxed security for development
CSRF_TRUSTED_ORIGINS = ['http://localhost:3000']
CORS_ALLOWED_ORIGINS = ['http://localhost:3000']

WEBHOOK_SIGNING_SECRET = os.getenv('WEBHOOK_SIGNING_SECRET')


# for dev email prints to console
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
SUPPORT_EMAIL = 'support-dev@loanservicing.example.com'
DEFAULT_FROM_EMAIL = 'noreply-dev@loanservices.example.com'
