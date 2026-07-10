from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated, IsAdminUser
from rest_framework_simplejwt.views import TokenObtainPairView
from .models import User, MFAMethod
from .serializers import UserSerializer, UserCreateSerializer, MFAMethodSerializer


class UserViewSet(viewsets.ModelViewSet):
    """
    ViewSet for User management
    Endpoints: list, create, retrieve, update, partial_update, destroy

    SECURITY: managing user accounts (list/create/update/delete) is restricted
    to admins (is_staff). Registration is NOT public — staff accounts are
    created by an admin. Self-service actions (profile, change_password,
    mfa_status) override the permission to the authenticated user themselves.
    """

    queryset = User.objects.filter(is_active=True)
    serializer_class = UserSerializer
    permission_classes = [IsAdminUser]

    def get_serializer_class(self):
        if self.action == 'create':
            return UserCreateSerializer
        return UserSerializer
    
    @action(detail=False, methods=['GET'], permission_classes=[IsAuthenticated])
    def profile(self, request):
        """Get current user profile"""
        serializer = self.get_serializer(request.user)
        return Response(serializer.data)
    
    @action(detail=False, methods=['POST'], permission_classes=[IsAuthenticated])
    def change_password(self, request):
        """Change user password"""
        user = request.user
        old_password = request.data.get('old_password')
        new_password = request.data.get('new_password')
        new_password_confirm = request.data.get('new_password_confirm')
        
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError as DjangoValidationError

        if not user.check_password(old_password):
            return Response(
                {'old_password': 'Incorrect password'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if not new_password or new_password != new_password_confirm:
            return Response(
                {'new_password': 'Passwords do not match'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Enforce the configured password-strength policy on the new password.
        try:
            validate_password(new_password, user=user)
        except DjangoValidationError as e:
            return Response({'new_password': list(e.messages)},
                            status=status.HTTP_400_BAD_REQUEST)

        user.set_password(new_password)
        user.save()

        return Response({'detail': 'Password changed successfully'})
    
    @action(detail=False, methods=['GET'], permission_classes=[IsAuthenticated])
    def mfa_status(self, request):
        """Get MFA status for current user"""
        mfa_methods = MFAMethod.objects.filter(user_id=request.user.id, is_verified=True)
        serializer = MFAMethodSerializer(mfa_methods, many=True)
        return Response({
            'mfa_enabled': request.user.mfa_enabled,
            'methods': serializer.data
        })


class LoginView(TokenObtainPairView):
    """
    JWT Token Obtain View with OAuth 2.0 support
    Returns access and refresh tokens upon successful authentication
    """
    
    permission_classes = [AllowAny]
