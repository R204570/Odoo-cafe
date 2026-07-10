"""Staff user management (admin-gated)."""
from apps.frontend.views.common import *  # noqa: F401,F403


class UsersListView(LoginRequiredMixin, ListView):
    """Display all system users"""
    model = User
    template_name = 'users/users.html'
    context_object_name = 'users'
    login_url = 'login'
    
    def dispatch(self, request, *args, **kwargs):
        """Only staff can access user management"""
        if not request.user.is_staff:
            return redirect('dashboard')
        return super().dispatch(request, *args, **kwargs)


class CreateUserView(LoginRequiredMixin, TemplateView):
    """Create new user"""
    template_name = 'users/user_form.html'
    login_url = 'login'
    
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_staff:
            return redirect('dashboard')
        return super().dispatch(request, *args, **kwargs)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['mode'] = 'create'
        return context
    
    def post(self, request, *args, **kwargs):
        try:
            username = request.POST.get('username')
            email = request.POST.get('email')
            password = request.POST.get('password')
            first_name = request.POST.get('first_name', '')
            last_name = request.POST.get('last_name', '')
            role = request.POST.get('role', 'staff')
            if role not in dict(User.ROLE_CHOICES):
                role = 'staff'
            is_staff = request.POST.get('is_staff') == 'on' or role == 'admin'
            is_active = request.POST.get('is_active', 'on') == 'on'

            # Validation
            if User.objects.filter(username=username).exists():
                messages.error(request, 'Username already exists')
                return render(request, self.template_name, {'mode': 'create'})
            
            if User.objects.filter(email=email).exists():
                messages.error(request, 'Email already exists')
                return render(request, self.template_name, {'mode': 'create'})
            
            if len(password) < 8:
                messages.error(request, 'Password must be at least 8 characters')
                return render(request, self.template_name, {'mode': 'create'})
            
            # Create user
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
                role=role,
                is_staff=is_staff,
                is_active=is_active
            )
            
            messages.success(request, f'User {username} created successfully')
            return redirect('users')
            
        except Exception as e:
            messages.error(request, f'Error creating user: {str(e)}')
            return render(request, self.template_name, {'mode': 'create'})


class EditUserView(LoginRequiredMixin, DetailView):
    """Edit user details"""
    model = User
    template_name = 'users/user_form.html'
    context_object_name = 'user'
    login_url = 'login'
    pk_url_kwarg = 'pk'
    
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_staff:
            return redirect('dashboard')
        return super().dispatch(request, *args, **kwargs)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['mode'] = 'edit'
        return context
    
    def post(self, request, *args, **kwargs):
        try:
            user = self.get_object()
            email = request.POST.get('email')
            first_name = request.POST.get('first_name', '')
            last_name = request.POST.get('last_name', '')
            role = request.POST.get('role', user.role)
            if role not in dict(User.ROLE_CHOICES):
                role = user.role
            is_staff = request.POST.get('is_staff') == 'on' or role == 'admin'
            is_active = request.POST.get('is_active', 'on') == 'on'
            password = request.POST.get('password', '').strip()
            
            # Check if email exists (other than current user)
            if email != user.email and User.objects.filter(email=email).exists():
                messages.error(request, 'Email already exists')
                return render(request, self.template_name, {
                    'user': user,
                    'mode': 'edit'
                })
            
            # Update user
            user.email = email
            user.first_name = first_name
            user.last_name = last_name
            user.role = role
            user.is_staff = is_staff
            user.is_active = is_active
            
            # Update password if provided
            if password:
                if len(password) < 8:
                    messages.error(request, 'Password must be at least 8 characters')
                    return render(request, self.template_name, {
                        'user': user,
                        'mode': 'edit'
                    })
                user.set_password(password)
            
            user.save()
            messages.success(request, f'User {user.username} updated successfully')
            return redirect('users')
            
        except Exception as e:
            messages.error(request, f'Error updating user: {str(e)}')
            return render(request, self.template_name, {
                'user': self.get_object(),
                'mode': 'edit'
            })


class DeleteUserView(LoginRequiredMixin, DetailView):
    """Delete user confirmation"""
    model = User
    template_name = 'users/user_confirm_delete.html'
    context_object_name = 'user'
    login_url = 'login'
    pk_url_kwarg = 'pk'
    
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_staff:
            return redirect('dashboard')
        return super().dispatch(request, *args, **kwargs)
    
    def post(self, request, *args, **kwargs):
        try:
            user = self.get_object()
            
            # Prevent deleting yourself
            if user.id == request.user.id:
                messages.error(request, 'You cannot delete your own account')
                return render(request, self.template_name, {'user': user})
            
            username = user.username
            user.delete()
            messages.success(request, f'User {username} deleted successfully')
            return redirect('users')
            
        except Exception as e:
            messages.error(request, f'Error deleting user: {str(e)}')
            return render(request, self.template_name, {'user': self.get_object()})
