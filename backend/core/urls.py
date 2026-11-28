from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import (
    HealthView, BranchViewSet, SamityViewSet, MemberViewSet,
    LoanProductViewSet, LoanApplicationViewSet, LoanAccountViewSet,
    SavingsProductViewSet, SavingsAccountViewSet, ChartOfAccountViewSet,
    JournalEntryViewSet,
)

router = DefaultRouter()
router.register('branches', BranchViewSet, basename='branch')
router.register('samities', SamityViewSet, basename='samity')
router.register('members', MemberViewSet, basename='member')
router.register('loan-products', LoanProductViewSet, basename='loan-product')
router.register('loan-applications', LoanApplicationViewSet, basename='loan-application')
router.register('loan-accounts', LoanAccountViewSet, basename='loan-account')
router.register('savings-products', SavingsProductViewSet, basename='savings-product')
router.register('savings-accounts', SavingsAccountViewSet, basename='savings-account')
router.register('chart-of-accounts', ChartOfAccountViewSet, basename='chart-of-account')
router.register('journal-entries', JournalEntryViewSet, basename='journal-entry')
urlpatterns = [path('health/', HealthView.as_view(), name='health'), path('', include(router.urls))]
