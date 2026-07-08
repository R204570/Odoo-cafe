from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.views import TokenObtainPairView
from .models import User, MFAMethod
from .serializers import UserSerializer, UserCreateSerializer, MFAMethodSerializer


class UserViewSet(viewsets.ModelViewSet):
    """
    ViewSet for User management
    Endpoints: list, create, retrieve, update, partial_update, destroy
    """
    
    queryset = User.objects.filter(is_active=True)
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    
    def get_permissions(self):
        if self.action == 'create':
            self.permission_classes = [AllowAny]
        return super().get_permissions()
    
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
        
        if not user.check_password(old_password):
            return Response(
                {'old_password': 'Incorrect password'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if new_password != new_password_confirm:
            return Response(
                {'new_password': 'Passwords do not match'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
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
