from rest_framework import serializers
from .models import Branch, Organization, StaffProfile, Samity, Member

class BranchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Branch
        fields = ['id', 'organization', 'name', 'code', 'address', 'is_active']

class SamitySerializer(serializers.ModelSerializer):
    class Meta:
        model = Samity
        fields = ['id', 'branch', 'code', 'name', 'meeting_day', 'meeting_location', 'is_active', 'created_at']
        read_only_fields = ['created_at']

class MemberSerializer(serializers.ModelSerializer):
    class Meta:
        model = Member
        fields = ['id', 'branch', 'samity', 'member_no', 'full_name', 'guardian_name', 'phone', 'address', 'gender', 'joined_on', 'status', 'created_at']
        read_only_fields = ['created_at']
    def validate(self, attrs):
        samity = attrs.get('samity', getattr(self.instance, 'samity', None))
        branch = attrs.get('branch', getattr(self.instance, 'branch', None))
        if samity and branch and samity.branch_id != branch.id:
            raise serializers.ValidationError('Member branch must match the selected samity branch.')
        return attrs
