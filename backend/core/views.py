from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import viewsets
from .models import Branch, Samity, Member
from .serializers import BranchSerializer, SamitySerializer, MemberSerializer

class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    def get(self, request):
        return Response({'service':'SBPS Microfinance API','status':'ok','phase':'member-samity'})

class BranchViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Branch.objects.filter(is_active=True).order_by('name')
    serializer_class = BranchSerializer
    permission_classes = [IsAuthenticated]

class SamityViewSet(viewsets.ModelViewSet):
    queryset = Samity.objects.select_related('branch').order_by('name')
    serializer_class = SamitySerializer
    permission_classes = [IsAuthenticated]

class MemberViewSet(viewsets.ModelViewSet):
    queryset = Member.objects.select_related('branch', 'samity').order_by('member_no')
    serializer_class = MemberSerializer
    permission_classes = [IsAuthenticated]
    search_fields = ['member_no', 'full_name', 'phone']
    filterset_fields = ['branch', 'samity', 'status', 'gender']
