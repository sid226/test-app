from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import Skill


class RegistrationForm(UserCreationForm):
    first_name = forms.CharField(label="Full name", max_length=150)
    email = forms.EmailField()
    account_type = forms.ChoiceField(
        choices=(
            ("user", "Regular user"),
            ("admin", "Admin"),
        ),
        initial="user",
        widget=forms.RadioSelect,
    )

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("first_name", "username", "email")


class SkillForm(forms.ModelForm):
    class Meta:
        model = Skill
        fields = ("name", "version", "description", "uploaded_file")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
        }

    def clean_uploaded_file(self):
        uploaded_file = self.cleaned_data["uploaded_file"]
        if uploaded_file.size > 10 * 1024 * 1024:
            raise forms.ValidationError("The uploaded file must be 10 MB or smaller.")
        return uploaded_file

    def clean(self):
        cleaned_data = super().clean()
        owner = self.instance.owner
        name = cleaned_data.get("name")
        version = cleaned_data.get("version")
        if (
            owner
            and name
            and version
            and Skill.objects.filter(owner=owner, name=name, version=version).exists()
        ):
            raise forms.ValidationError(
                "You already have this skill name and version. Use a new version number."
            )
        return cleaned_data
