from django import forms
from .models import ContactMessage, Service, DownloadLead

INPUT_CLASSES = (
    "w-full bg-darkBg/80 border border-white/10 rounded-xl px-4 py-3 text-sm "
    "text-white focus:outline-none focus:border-maroon-glow transition-colors"
)


FILE_CLASSES = (
    "w-full bg-darkBg/80 border border-white/10 rounded-xl px-4 py-2.5 text-sm "
    "text-gray-300 file:mr-4 file:rounded-lg file:border-0 file:bg-maroon/60 "
    "file:px-4 file:py-2 file:text-white file:text-xs"
)
MAX_PHOTO_MB = 3


class ContactForm(forms.ModelForm):
    """
    Contact Us / Apply Now form. Name, email, phone and message are required;
    the "Admission Details" block mirrors the printed TecNsol admission form
    and is optional, so a visitor can enrol in one go or leave it for later.
    """
    service_needed = forms.ModelChoiceField(
        queryset=Service.objects.all(),
        required=False,
        empty_label="General Inquiry / Not Sure Yet",
        widget=forms.Select(attrs={'class': INPUT_CLASSES}),
    )

    ADMISSION_FIELDS = [
        'father_name', 'cnic', 'date_of_birth', 'gender', 'home_address', 'city',
        'highest_qualification', 'guardian_name', 'guardian_relationship',
        'guardian_phone', 'batch_timing', 'class_mode', 'photo',
    ]

    class Meta:
        model = ContactMessage
        fields = ['name', 'email', 'phone', 'service_needed', 'message',
                  'father_name', 'cnic', 'date_of_birth', 'gender', 'home_address',
                  'city', 'highest_qualification', 'guardian_name',
                  'guardian_relationship', 'guardian_phone', 'batch_timing',
                  'class_mode', 'photo']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'John Doe'}),
            'email': forms.EmailInput(attrs={'placeholder': 'john@company.com'}),
            'phone': forms.TextInput(attrs={'placeholder': '03xx-xxxxxxx'}),
            'message': forms.Textarea(attrs={
                'rows': 4, 'placeholder': 'Tell us about your project goals and timeline...'}),
            'father_name': forms.TextInput(attrs={'placeholder': "Father's full name"}),
            'cnic': forms.TextInput(attrs={'placeholder': '00000-0000000-0'}),
            'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
            'home_address': forms.TextInput(attrs={'placeholder': 'House, street, area'}),
            'city': forms.TextInput(attrs={'placeholder': 'Faisalabad'}),
            'highest_qualification': forms.TextInput(attrs={'placeholder': 'e.g. Intermediate, BS CS'}),
            'guardian_name': forms.TextInput(),
            'guardian_relationship': forms.TextInput(attrs={'placeholder': 'e.g. Father, Brother'}),
            'guardian_phone': forms.TextInput(attrs={'placeholder': '03xx-xxxxxxx'}),
            'photo': forms.ClearableFileInput(attrs={'accept': 'image/*'}),
        }
        labels = {
            'name': 'Your Name',
            'email': 'Email Address',
            'phone': 'Contact Number',
            'service_needed': 'Service / Course Needed',
            'message': 'Your Message',
            'photo': 'Student Photo',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['phone'].required = True
        for name in ('gender', 'batch_timing', 'class_mode'):
            self.fields[name].choices = [('', 'Select...')] + list(self.fields[name].choices)[1:]
        for name, field in self.fields.items():
            if isinstance(field.widget, forms.ClearableFileInput):
                field.widget.attrs['class'] = FILE_CLASSES
            else:
                field.widget.attrs.setdefault('class', INPUT_CLASSES)

    def clean_photo(self):
        photo = self.cleaned_data.get('photo')
        if photo and hasattr(photo, 'size') and photo.size > MAX_PHOTO_MB * 1024 * 1024:
            raise forms.ValidationError(f"Photo must be smaller than {MAX_PHOTO_MB} MB.")
        return photo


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
