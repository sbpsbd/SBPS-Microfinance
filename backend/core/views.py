            return Response({'service': 'SBPS Microfinance API', 'status': 'unavailable'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({'service': 'SBPS Microfinance API', 'status': 'ok', 'phase': 'loan-management', 'database': 'ok'})

class BranchViewSet(viewsets.ModelViewSet):
    queryset = Branch.objects.filter(is_active=True).order_by('name')
    def get_queryset(self): return scope_queryset(super().get_queryset(), self.request.user, relation='id')
    serializer_class = BranchSerializer
    permission_classes = [SBPSPermission]

class SamityViewSet(viewsets.ModelViewSet):
    queryset = Samity.objects.select_related('branch').order_by('name')