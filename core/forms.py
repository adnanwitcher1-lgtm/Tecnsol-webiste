from django import forms
from .models import ContactMessage, Service, DownloadLead

INPUT_CLASSES = (
    "w-full bg-darkBg/80 border border-white/10 rounded-xl px-4 py-3 text-sm "
    "text-white focus:outline-none focus:border-maroon-glow transition-colors"
)


class ContactForm(forms.ModelForm):
    """Contact Us form: name, email, phone, service and message."""
    service_needed = forms.ModelChoiceField(
        queryset=Service.objects.all(),
        required=False,
        empty_label="General Inquiry / Not Sure Yet",
        widget=forms.Select(attrs={'class': INPUT_CLASSES}),
    )

    class Meta:
        model = ContactMessage
        fields = ['name', 'email', 'phone', 'service_needed', 'message']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'John Doe'}),
            'email': forms.EmailInput(attrs={'placeholder': 'john@company.com'}),
            'phone': forms.TextInput(attrs={'placeholder': '03xx-xxxxxxx'}),
            'message': forms.Textarea(attrs={
                'rows': 4, 'placeholder': 'Tell us about your project goals and timeline...'}),
        }
        labels = {
            'name': 'Your Name',
            'email': 'Email Address',
            'phone': 'Contact Number',
            'service_needed': 'Service / Course Needed',
            'message': 'Your Message',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['phone'].required = True
        self.fields['email'].required = True
        self.fields['message'].required = True
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', INPUT_CLASSES)


class AdmissionForm(forms.ModelForm):
    """The "Get Admission" form: short, mobile friendly, saved as an admission lead."""
    course_choice = forms.ChoiceField(
        label="Course", choices=[('', 'Select your course')] + list(ContactMessage.COURSE_CHOICES))
    gender = forms.ChoiceField(
        choices=ContactMessage.GENDER_CHOICES, widget=forms.RadioSelect(attrs={'class': 'peer sr-only'}))
    class_mode = forms.ChoiceField(
        label="Mode of Class", choices=ContactMessage.MODE_CHOICES,
        widget=forms.RadioSelect(attrs={'class': 'peer sr-only'}))
    # honeypot: real visitors never see or fill this; bots usually do
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={'tabindex': '-1', 'autocomplete': 'off'}))

    class Meta:
        model = ContactMessage
        fields = ['name', 'father_name', 'phone', 'city', 'course_choice', 'course_other',
                  'gender', 'guardian_phone', 'class_mode']
        labels = {
            'name': 'Full Name',
            'father_name': "Father's Name",
            'phone': 'WhatsApp Number',
            'city': 'City',
            'course_other': 'Course name',
            'guardian_phone': 'Guardian Contact Number (optional)',
        }
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'Your full name'}),
            'father_name': forms.TextInput(attrs={'placeholder': "Father's full name"}),
            'phone': forms.TextInput(attrs={'placeholder': '03xx-xxxxxxx', 'inputmode': 'tel'}),
            'city': forms.TextInput(attrs={'placeholder': 'e.g. Faisalabad'}),
            'course_other': forms.TextInput(attrs={'placeholder': 'Write the course you want'}),
            'guardian_phone': forms.TextInput(attrs={'placeholder': '03xx-xxxxxxx', 'inputmode': 'tel'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ('name', 'father_name', 'phone', 'city'):
            self.fields[name].required = True
        self.fields['guardian_phone'].required = False
        self.fields['course_other'].required = False
        for name, field in self.fields.items():
            if not isinstance(field.widget, (forms.RadioSelect, forms.HiddenInput)) and name != 'website':
                field.widget.attrs.setdefault('class', INPUT_CLASSES)

    @staticmethod
    def _check_phone(value, label):
        digits = ''.join(ch for ch in value if ch.isdigit())
        if len(digits) < 10 or len(digits) > 15:
            raise forms.ValidationError(f"Please enter a valid {label} (at least 10 digits).")
        return value.strip()

    def clean_phone(self):
        return self._check_phone(self.cleaned_data['phone'], 'WhatsApp number')

    def clean_guardian_phone(self):
        value = (self.cleaned_data.get('guardian_phone') or '').strip()
        return self._check_phone(value, 'guardian number') if value else ''

    def clean(self):
        data = super().clean()
        if data.get('course_choice') == 'other' and not (data.get('course_other') or '').strip():
            self.add_error('course_other', "Please write the course name.")
        if data.get('course_choice') != 'other':
            data['course_other'] = ''
        return data


class DownloadLeadForm(forms.ModelForm):
    class Meta:
        model = DownloadLead
        fields = ['name', 'phone', 'email']
        widgets = {
            'name': forms.TextInput(attrs={
                'placeholder': 'John Doe', 'class': INPUT_CLASSES, 'required': True,
            }),
            'phone': forms.TextInput(attrs={
                'placeholder': '03xx-xxxxxxx', 'class': INPUT_CLASSES, 'required': True,
            }),
            'email': forms.EmailInput(attrs={
                'placeholder': 'john@company.com', 'class': INPUT_CLASSES, 'required': True,
            }),
        }
        labels = {
            'name': 'Your Name',
            'phone': 'Phone Number',
            'email': 'Email Address',
        }
