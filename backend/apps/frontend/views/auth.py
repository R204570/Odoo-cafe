"""Authentication views (login)."""
from apps.frontend.views.common import *  # noqa: F401,F403


class LoginFormView(LoginView):
    template_name = 'auth/login.html'
    form_class = AuthenticationForm
    next_page = 'dashboard'
    
    def get_success_url(self):
        """Redirect based on user role"""
        if hasattr(self.request.user, 'role') and self.request.user.role == 'kitchen':
            return reverse('kitchen_display')
        return reverse('dashboard')
