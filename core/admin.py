from django.contrib import admin
from datetime import datetime, timedelta

from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import path
from django.utils import timezone
from django.utils.html import format_html

from .exports import build_excel, build_pdf

from .models import (
    SiteSettings, Service, Project, TechStackItem,
    Collaboration, Partner, Testimonial, ContactMessage, DownloadLead,
    AboutSection, Expertise, TeamMember,
)


@admin.register(SiteSettings)
class SiteSettingsAdmin(admin.ModelAdmin):
    fieldsets = (
        ("Hero Section", {
            'fields': (
                'hero_badge_text', 'hero_heading_line1', 'hero_heading_highlight',
                'hero_heading_line2', 'hero_subtitle',
            )
        }),
        ("Hero Stats", {
            'fields': (
                'stat_projects_delivered', 'stat_satisfied_clients_pct',
                'stat_code_commits_k', 'stat_uptime_pct',
            )
        }),
        ("Contact Details", {
            'fields': ('contact_email', 'contact_phone', 'contact_location',
                       'contact_intro', 'map_embed_url')
        }),
        ("Admission Page (Get Admission button)", {
            'fields': ('admission_bg_image', 'admission_title', 'admission_subtitle'),
            'description': 'Upload a picture here and it appears behind the Get Admission form.',
        }),
        ("Social Links", {
            'fields': ('github_url', 'linkedin_url', 'twitter_url', 'discord_url',
                       'facebook_url', 'instagram_url', 'youtube_url')
        }),
    )

    def has_add_permission(self, request):
        # Only one SiteSettings row should ever exist.
        return not SiteSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ('title', 'thumb', 'fee', 'duration', 'icon_class', 'tags', 'order')
    list_editable = ('order',)
    search_fields = ('title', 'description', 'tags')
    prepopulated_fields = {'slug': ('title',)}
    ordering = ('order',)
    fieldsets = (
        (None, {
            'fields': ('title', 'slug', 'icon_class', 'image', 'order')
        }),
        ("Card & Detail Page Content", {
            'fields': ('description', 'detail_description', 'tags')
        }),
        ("Apply Now Details", {
            'fields': ('fee', 'duration'),
            'description': "Shown on this service's detail page (More Info), above the Apply Now button."
        }),
        ("Download Button (optional)", {
            'fields': ('outline_pdf',),
            'description': ("Upload a course outline PDF to show a Download button next to Apply Now. "
                             "Visitors fill Name/Phone/Email before it downloads — see Outline Download Leads below."),
        }),
    )

    @admin.display(description="Image")
    def thumb(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="height:40px;border-radius:6px;" />', obj.image.url)
        return "—"


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'tagline', 'thumb', 'is_featured', 'order', 'created_at')
    list_editable = ('is_featured', 'order')
    list_filter = ('category', 'is_featured')
    search_fields = ('title', 'description', 'tags', 'tagline')
    prepopulated_fields = {'slug': ('title',)}
    ordering = ('order', '-created_at')

    @admin.display(description="Preview")
    def thumb(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="height:40px;border-radius:6px;" />', obj.image.url)
        return "—"


@admin.register(TechStackItem)
class TechStackItemAdmin(admin.ModelAdmin):
    list_display = ('name', 'category_label', 'icon_class', 'icon_image_url', 'website_url', 'order')
    list_editable = ('order',)
    search_fields = ('name', 'category_label')
    ordering = ('order',)


@admin.register(Collaboration)
class CollaborationAdmin(admin.ModelAdmin):
    list_display = ('name', 'thumb', 'quote_author', 'order')
    list_editable = ('order',)
    search_fields = ('name', 'quote', 'quote_author')
    ordering = ('order',)
    fieldsets = (
        (None, {
            'fields': ('name', 'logo', 'order')
        }),
        ("Testimonial Slider (optional)", {
            'fields': ('quote', 'quote_author'),
            'description': "Fill these in to show a quote under this photo in the slider. Leave blank to show just the photo and Name."
        }),
        ("Link (optional)", {
            'fields': ('website_url',)
        }),
    )

    @admin.display(description="Photo")
    def thumb(self, obj):
        if obj.logo:
            return format_html(
                '<img src="{}" style="height:36px;border-radius:6px;background:#111;padding:4px;" />',
                obj.logo.url)
        return "—"


@admin.register(Partner)
class PartnerAdmin(admin.ModelAdmin):
    list_display = ('name', 'thumb', 'website_url', 'order')
    list_editable = ('order',)
    search_fields = ('name',)
    ordering = ('order',)

    @admin.display(description="Logo")
    def thumb(self, obj):
        if obj.logo:
            return format_html(
                '<img src="{}" style="height:32px;border-radius:6px;background:#111;padding:4px;" />',
                obj.logo.url)
        return "—"

    
@admin.register(Testimonial)
class TestimonialAdmin(admin.ModelAdmin):
    list_display = ('name', 'role', 'rating', 'thumb', 'order')
    list_editable = ('order',)
    search_fields = ('name', 'role', 'review')
    ordering = ('order',)

    @admin.display(description="Avatar")
    def thumb(self, obj):
        if obj.avatar:
            return format_html(
                '<img src="{}" style="height:36px;width:36px;border-radius:50%;object-fit:cover;" />',
                obj.avatar.url)
        return "—"


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    """Leads: every Contact Us / Apply Now submission + full admission form data."""
    list_display = ('name', 'lead_type', 'phone', 'course_col', 'batch_timing', 'class_mode',
                    'city', 'is_read', 'created_at')
    list_editable = ('is_read',)
    list_filter = ('lead_type', 'is_read', 'service_needed', 'course_choice', 'batch_timing',
                   'class_mode', 'gender', 'created_at')
    search_fields = ('name', 'email', 'phone', 'cnic', 'father_name', 'city',
                     'guardian_name', 'guardian_phone', 'message', 'service_needed__title')
    date_hierarchy = 'created_at'
    ordering = ('-created_at',)
    readonly_fields = ('created_at', 'photo_preview')
    actions = ['export_selected_excel', 'export_selected_pdf', 'mark_as_read']
    change_list_template = 'admin/core/contactmessage/change_list.html'
    change_form_template = 'admin/core/contactmessage/change_form.html'

    fieldsets = (
        ("Inquiry (Contact Us form)", {
            'fields': ('lead_type', 'name', 'email', 'phone', 'service_needed', 'message', 'is_read', 'created_at')
        }),
        ("1. Personal Information", {
            'fields': ('photo', 'photo_preview', 'father_name', 'cnic', 'date_of_birth', 'gender',
                       'home_address', 'city', 'highest_qualification')
        }),
        ("2. Guardian / Emergency Contact", {
            'fields': ('guardian_name', 'guardian_relationship', 'guardian_phone')
        }),
        ("3. Course Enrollment Details", {
            'fields': ('course_choice', 'course_other', 'batch_timing', 'class_mode', 'budget')
        }),
    )

    # ---- columns ----
    @admin.display(description="Course")
    def course_col(self, obj):
        return obj.course_label() or "\u2014"

    @admin.display(description="Photo preview")
    def photo_preview(self, obj):
        if obj and obj.photo:
            return format_html('<img src="{}" style="height:120px;border-radius:8px;" />', obj.photo.url)
        return "\u2014"

    # ---- downloads ----
    def get_urls(self):
        info = self.opts.app_label, self.opts.model_name
        custom = [
            path('export-excel/', self.admin_site.admin_view(self.export_excel_view),
                 name='%s_%s_export_excel' % info),
            path('export-pdf/', self.admin_site.admin_view(self.export_pdf_view),
                 name='%s_%s_export_pdf' % info),
            path('<path:object_id>/pdf/', self.admin_site.admin_view(self.single_pdf_view),
                 name='%s_%s_pdf' % info),
        ]
        return custom + super().get_urls()

    def _filtered_leads(self, request):
        """
        Leads matching the current list filters/search, then narrowed by an
        optional date range: ?range=today|yesterday|week|month or
        ?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD (either may be blank).
        Sets self._range_label for use in file names.
        """
        params = request.GET.copy()
        rng = params.pop('range', [''])[0]
        date_from = params.pop('date_from', [''])[0]
        date_to = params.pop('date_to', [''])[0]
        request.GET = params           # keep Django's own filters from tripping on our params
        try:
            qs = self.get_changelist_instance(request).queryset
        except Exception:
            qs = self.get_queryset(request)

        today = timezone.localdate()
        if rng == 'today':
            start = end = today
        elif rng == 'yesterday':
            start = end = today - timedelta(days=1)
        elif rng == 'week':
            start, end = today - timedelta(days=6), today
        elif rng == 'month':
            start, end = today.replace(day=1), today
        else:
            start, end = self._parse_date(date_from), self._parse_date(date_to)
        if start:
            qs = qs.filter(created_at__date__gte=start)
        if end:
            qs = qs.filter(created_at__date__lte=end)

        if start and end and start == end:
            self._range_label = start.isoformat()
        elif start or end:
            self._range_label = f"{start.isoformat() if start else 'start'}_to_{end.isoformat() if end else 'now'}"
        else:
            self._range_label = ''
        return qs.select_related('service_needed')

    @staticmethod
    def _parse_date(value):
        try:
            return datetime.strptime(value, '%Y-%m-%d').date() if value else None
        except ValueError:
            return None

    def _stamp(self):
        label = getattr(self, '_range_label', '')
        return label or timezone.localtime().strftime('%Y%m%d-%H%M')

    def _excel_response(self, leads):
        resp = HttpResponse(
            build_excel(leads),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        resp['Content-Disposition'] = f'attachment; filename="tecnsol-leads-{self._stamp()}.xlsx"'
        return resp

    def _pdf_response(self, data, name):
        resp = HttpResponse(data, content_type='application/pdf')
        resp['Content-Disposition'] = f'attachment; filename="{name}"'
        return resp

    def export_excel_view(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied
        return self._excel_response(self._filtered_leads(request))

    def export_pdf_view(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied
        leads = self._filtered_leads(request)
        return self._pdf_response(build_pdf(leads), f'tecnsol-leads-{self._stamp()}.pdf')

    def single_pdf_view(self, request, object_id):
        if not self.has_view_permission(request):
            raise PermissionDenied
        lead = get_object_or_404(ContactMessage.objects.select_related('service_needed'), pk=object_id)
        safe = ''.join(ch if ch.isalnum() else '-' for ch in lead.name).strip('-') or 'lead'
        return self._pdf_response(build_pdf([lead], summary=False, message_pages=True),
                                  f'admission-form-{lead.pk}-{safe}.pdf')

    # ---- bulk actions (tick rows -> Action dropdown) ----
    @admin.action(description="Download selected leads as Excel (.xlsx)")
    def export_selected_excel(self, request, queryset):
        return self._excel_response(queryset.select_related('service_needed'))

    @admin.action(description="Download selected leads as PDF (admission forms)")
    def export_selected_pdf(self, request, queryset):
        return self._pdf_response(build_pdf(queryset.select_related('service_needed')),
                                  f'tecnsol-leads-{self._stamp()}.pdf')

    @admin.action(description="Mark selected as read")
    def mark_as_read(self, request, queryset):
        updated = queryset.update(is_read=True)
        self.message_user(request, f"{updated} lead(s) marked as read.")


@admin.register(DownloadLead)
class DownloadLeadAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'phone', 'service', 'created_at')
    list_filter = ('service',)
    search_fields = ('name', 'email', 'phone', 'service__title')
    readonly_fields = ('name', 'phone', 'email', 'service', 'created_at')
    ordering = ('-created_at',)

    def has_add_permission(self, request):
        return False


@admin.register(AboutSection)
class AboutSectionAdmin(admin.ModelAdmin):
    fieldsets = (
        ("Copy", {
            'fields': ('eyebrow_text', 'heading_line1', 'heading_highlight', 'description')
        }),
        ("Image & Stats", {
            'fields': ('image', 'years_experience', 'team_members_count')
        }),
    )

    def has_add_permission(self, request):
        return not AboutSection.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Expertise)
class ExpertiseAdmin(admin.ModelAdmin):
    list_display = ('title', 'icon_class', 'proficiency_pct', 'order')
    list_editable = ('order', 'proficiency_pct')
    search_fields = ('title', 'description')
    ordering = ('order',)


@admin.register(TeamMember)
class TeamMemberAdmin(admin.ModelAdmin):
    list_display = ('name', 'role', 'thumb', 'order')
    list_editable = ('order',)
    search_fields = ('name', 'role')
    ordering = ('order',)

    @admin.display(description="Photo")
    def thumb(self, obj):
        if obj.photo:
            return format_html(
                '<img src="{}" style="height:40px;width:40px;border-radius:50%;object-fit:cover;" />',
                obj.photo.url)
        return "—"


admin.site.site_header = "Tecnsol Admin"
admin.site.site_title = "Tecnsol Admin Portal"
admin.site.index_title = "Manage Website Content"
