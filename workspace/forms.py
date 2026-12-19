import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import Project, Task, TaskComment, UserProfile

User = get_user_model()


class StyledFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "field-input")


class RegistrationForm(StyledFormMixin, UserCreationForm):
    email = forms.EmailField()
    display_name = forms.CharField(max_length=80, required=False, label="Name")

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "display_name", "password1", "password2")

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account already uses this email address.")
        return email

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            user.profile.display_name = self.cleaned_data["display_name"]
            user.profile.save()
        return user


class ProjectForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Project
        fields = ("name", "description", "color")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "color": forms.TextInput(attrs={"type": "color", "class": "color-input"}),
        }

    def clean_color(self):
        color = self.cleaned_data["color"]
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise forms.ValidationError("Choose a valid six-digit hex color.")
        return color


class TaskForm(StyledFormMixin, forms.ModelForm):
    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assignee"].queryset = User.objects.filter(
            project_memberships__project=project
        ).order_by("username").distinct()
        self.fields["assignee"].required = False
        self.fields["due_date"].widget = forms.DateInput(attrs={"type": "date", "class": "field-input"})
        self.fields["description"].widget.attrs.update({"rows": 5})

    class Meta:
        model = Task
        fields = ("title", "description", "status", "assignee", "priority", "due_date")


class CommentForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = TaskComment
        fields = ("body",)
        labels = {"body": "Add a comment"}
        widgets = {"body": forms.Textarea(attrs={"rows": 3, "placeholder": "Add to the conversation…"})}


class InviteForm(StyledFormMixin, forms.Form):
    identifier = forms.CharField(label="Username or email", max_length=254)

    def clean_identifier(self):
        value = self.cleaned_data["identifier"].strip()
        user = User.objects.filter(username__iexact=value).first()
        if not user:
            email_matches = User.objects.filter(email__iexact=value)
            if email_matches.count() > 1:
                raise forms.ValidationError("More than one account uses that email. Use a username instead.")
            user = email_matches.first()
        if user is None:
            raise forms.ValidationError("No account found with that username or email.")
        self.user = user
        return value


class ProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ("display_name", "avatar_url")
        labels = {"avatar_url": "Avatar image URL (optional)"}
