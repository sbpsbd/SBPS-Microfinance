from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import HealthView, BranchViewSet, SamityViewSet, MemberViewSet

router = DefaultRouter()
router.register('branches', BranchViewSet, basename='branch')
router.register('samities', SamityViewSet, basename='samity')
router.register('members', MemberViewSet, basename='member')
urlpatterns = [path('health/', HealthView.as_view(), name='health'), path('', include(router.urls))]
