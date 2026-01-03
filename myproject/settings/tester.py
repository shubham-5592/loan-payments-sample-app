from .base import *

DEBUG = True

# Use in-memory database for fast tests
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.TokenAuthentication',
    ]
}

# Disable migrations for faster test runs
class DisableMigrations:
    def __contains__(self, item):
        return True
    def __getitem__(self, item):
        return None

MIGRATION_MODULES = DisableMigrations()

# Console email backend for tests
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

# Disable password hashing for faster tests
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.MD5PasswordHasher',
]
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', "abcd1234!@#$defaultsecretkeyforlocaldevonly")
WEBHOOK_SIGNING_SECRET = os.environ.get('WEBHOOK_SIGNING_SECRET', 'whsec_testsecretforlocaldevonly')
SUPPORT_EMAIL = 'support-test@loanservicing.example.com'
DEFAULT_FROM_EMAIL = 'noreply-test@loanservices.example.com'