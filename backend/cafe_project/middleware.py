"""
Custom middleware for CAFE POS.

SecurityHeadersMiddleware adds a real Content-Security-Policy and a few
supporting response headers. Django 4.2 has no built-in CSP support, so the
`SECURE_CONTENT_SECURITY_POLICY` setting that used to live in settings was a
no-op. This middleware emits the policy defined in `settings.CONTENT_SECURITY_POLICY`.
"""

from django.conf import settings


class SecurityHeadersMiddleware:
    """Attach CSP and hardening headers to every response."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.csp = getattr(settings, 'CONTENT_SECURITY_POLICY', '')
        self.permissions_policy = getattr(
            settings,
            'PERMISSIONS_POLICY',
            'geolocation=(), microphone=(), camera=()',
        )

    def __call__(self, request):
        response = self.get_response(request)

        if self.csp and 'Content-Security-Policy' not in response:
            response['Content-Security-Policy'] = self.csp

        if 'Permissions-Policy' not in response:
            response['Permissions-Policy'] = self.permissions_policy

        # Defence-in-depth in case a proxy strips Django's own header.
        response.setdefault('X-Content-Type-Options', 'nosniff')

        return response
