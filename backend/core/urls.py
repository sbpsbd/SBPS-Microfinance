from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .auth_views import csrf_cookie, session_login, session_logout, session_me
from .views import (
    HealthView, SubledgerReconciliationReportView, BranchViewSet, SamityViewSet, BranchSamityViewSet, EmployeeViewSet, WorkingAreaLogViewSet, MemberViewSet, MemberGroupViewSet, MemberCategoryViewSet, MemberDetailViewSet, MemberPassbookStockViewSet, MemberPassbookViewSet, MemberApprovalViewSet, MemberPassbookAdminViewSet, OnlyMembersInfoViewSet,
    LoanProductViewSet, LoanApplicationViewSet, LoanAccountViewSet, LoanAdvanceReceiptViewSet, LoanRebateViewSet, LoanWriteOffViewSet, RecoveryFollowUpViewSet, LoanRescheduleRequestViewSet, CollectionTargetViewSet, LoanProvisioningView, LoanInsuranceView, RecoveryPerformanceReportView, PortfolioRiskReportView,
    SavingsProductViewSet, SavingsAccountViewSet, SavingsSchemeViewSet, SavingsMaturityQuoteViewSet, ChartOfAccountViewSet,
    JournalEntryViewSet, TellerCloseViewSet, BankStatementLineViewSet, FieldCollectionSheetViewSet, TrialBalanceReportView, IncomeExpenditureReportView,
    BalanceSheetReportView, AccountLedgerReportView, CashbookReportView, ApprovalQueueView, OperationalReportView, ReportCatalogView, PKSFDataReportView, PKSFFinancialReportView, MRADataReportView, BankReconciliationReportView, DesignationViewSet, InvestorViewSet, LoanPurposeViewSet, HolidayViewSet, ProcessConfigViewSet, ApprovalCeilingViewSet, ProductMappingViewSet, AccountMappingViewSet, ApplicationSettingViewSet, FamilyGraceRuleViewSet, OpeningBalanceBatchViewSet, MemberOpeningBalanceBatchViewSet,
)

router = DefaultRouter()
router.register('branches', BranchViewSet, basename='branch')
router.register('samities', SamityViewSet, basename='samity')
router.register('samities-branch', BranchSamityViewSet, basename='branch-samity')
router.register('employees', EmployeeViewSet, basename='employee')
router.register('working-area-logs', WorkingAreaLogViewSet, basename='working-area-log')
router.register('members', MemberViewSet, basename='member')
router.register('member-approvals', MemberApprovalViewSet, basename='member-approval')
router.register('member-groups', MemberGroupViewSet, basename='member-group')
router.register('member-categories', MemberCategoryViewSet, basename='member-category')
router.register('member-details', MemberDetailViewSet, basename='member-detail')
router.register('member-passbook-stock', MemberPassbookStockViewSet, basename='member-passbook-stock')
router.register('member-passbooks', MemberPassbookViewSet, basename='member-passbook')
router.register('member-passbooks-admin', MemberPassbookAdminViewSet, basename='member-passbook-admin')
router.register('only-members-info', OnlyMembersInfoViewSet, basename='only-members-info')
router.register('loan-products', LoanProductViewSet, basename='loan-product')
router.register('loan-applications', LoanApplicationViewSet, basename='loan-application')
router.register('loan-accounts', LoanAccountViewSet, basename='loan-account')
router.register('loan-advance-receipts', LoanAdvanceReceiptViewSet, basename='loan-advance-receipt')
router.register('loan-rebates', LoanRebateViewSet, basename='loan-rebate')
router.register('loan-writeoffs', LoanWriteOffViewSet, basename='loan-writeoff')
router.register('recovery-followups', RecoveryFollowUpViewSet, basename='recovery-followup')
router.register('collection-targets', CollectionTargetViewSet, basename='collection-target')
router.register('loan-reschedules', LoanRescheduleRequestViewSet, basename='loan-reschedule')
router.register('savings-products', SavingsProductViewSet, basename='savings-product')
router.register('savings-accounts', SavingsAccountViewSet, basename='savings-account')
router.register('savings-schemes', SavingsSchemeViewSet, basename='savings-scheme')
router.register('savings-maturity-quotes', SavingsMaturityQuoteViewSet, basename='savings-maturity-quote')
router.register('chart-of-accounts', ChartOfAccountViewSet, basename='chart-of-account')
router.register('journal-entries', JournalEntryViewSet, basename='journal-entry')
router.register('teller-closes', TellerCloseViewSet, basename='teller-close')
router.register('bank-statement-lines', BankStatementLineViewSet, basename='bank-statement-line')
router.register('field-collection-sheets', FieldCollectionSheetViewSet, basename='field-collection-sheet')
router.register('designations', DesignationViewSet, basename='designation')
router.register('investors', InvestorViewSet, basename='investor')
router.register('purposes', LoanPurposeViewSet, basename='loan-purpose')
router.register('holidays', HolidayViewSet, basename='holiday')
router.register('time-setup', ProcessConfigViewSet, basename='time-setup')
router.register('approval-ceilings', ApprovalCeilingViewSet, basename='approval-ceiling')
router.register('product-mappings', ProductMappingViewSet, basename='product-mapping')
router.register('account-mappings', AccountMappingViewSet, basename='account-mapping')
router.register('application-settings', ApplicationSettingViewSet, basename='application-setting')
router.register('family-grace-rules', FamilyGraceRuleViewSet, basename='family-grace-rule')
router.register('opening-balance-batches', OpeningBalanceBatchViewSet, basename='opening-balance-batch')
router.register('member-opening-balance-batches', MemberOpeningBalanceBatchViewSet, basename='member-opening-balance-batch')
urlpatterns = [
    path('auth/csrf/', csrf_cookie, name='auth-csrf'),
    path('auth/login/', session_login, name='auth-login'),
    path('auth/me/', session_me, name='auth-me'),
    path('auth/logout/', session_logout, name='auth-logout'),
    path('health/', HealthView.as_view(), name='health'),
    path('approvals/queue/', ApprovalQueueView.as_view(), name='approval-queue'),
    path('reports/bank-reconciliation/', BankReconciliationReportView.as_view(), name='bank-reconciliation-summary'),
    path('reports/subledger-reconciliation/', SubledgerReconciliationReportView.as_view(), name='subledger-reconciliation'),
    path('reports/mra/<slug:report_key>/', MRADataReportView.as_view(), name='mra-data-report'),
    path('reports/pksf-financial/<slug:report_key>/', PKSFFinancialReportView.as_view(), name='pksf-financial-report'),
    path('reports/pksf/<slug:report_key>/', PKSFDataReportView.as_view(), name='pksf-data-report'),
    path('reports/catalog/', ReportCatalogView.as_view(), name='report-catalog'),
    path('reports/operational/<slug:report_key>/', OperationalReportView.as_view(), name='operational-report'),
    path('reports/recovery-performance/', RecoveryPerformanceReportView.as_view(), name='recovery-performance'),
    path('reports/portfolio-risk/', PortfolioRiskReportView.as_view(), name='portfolio-risk'),
    path('provisioning/', LoanProvisioningView.as_view(), name='loan-provisioning'),
    path('provisioning/<int:policy_id>/', LoanProvisioningView.as_view(), name='loan-provisioning-policy'),
    path('provisioning/runs/<int:run_id>/', LoanProvisioningView.as_view(), name='loan-provisioning-run'),
    path('insurance/<slug:resource>/', LoanInsuranceView.as_view(), name='loan-insurance-resource'),
    path('insurance/claims/<int:record_id>/', LoanInsuranceView.as_view(), name='loan-insurance-claim-action'),
    path('reports/trial-balance/', TrialBalanceReportView.as_view(), name='trial-balance'),
    path('reports/income-expenditure/', IncomeExpenditureReportView.as_view(), name='income-expenditure'),
    path('reports/balance-sheet/', BalanceSheetReportView.as_view(), name='balance-sheet'),
    path('reports/account-ledger/', AccountLedgerReportView.as_view(), name='account-ledger'),
    path('reports/cashbook/', CashbookReportView.as_view(), name='cashbook'),
    path('', include(router.urls)),
]
