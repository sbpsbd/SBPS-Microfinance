from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import HealthView, BranchViewSet, SamityViewSet, MemberViewSet, LoanProductViewSet, LoanApplicationViewSet, LoanAccountViewSet

router = DefaultRouter()
router.register('branches', BranchViewSet, basename='branch')
router.register('samities', SamityViewSet, basename='samity')
router.register('members', MemberViewSet, basename='member')
router.register('loan-products', LoanProductViewSet, basename='loan-product')
router.register('loan-applications', LoanApplicationViewSet, basename='loan-application')
router.register('loan-accounts', LoanAccountViewSet, basename='loan-account')
urlpatterns = [path('health/', HealthView.as_view(), name='health'), path('', include(router.urls))]
