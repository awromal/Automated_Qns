"""Accessible Bootstrap-styled authentication forms."""
from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm


class StyledLoginForm(AuthenticationForm):
    """Sign-in form with autofill, identifier hygiene, and mobile hints."""

    username = forms.CharField(
        label="Username",
        max_length=150,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "autocomplete": "username",
                "autocorrect": "off",
                "autocapitalize": "none",
                "spellcheck": "false",
                "enterkeyhint": "next",
                "autofocus": True,
            }
        ),
    )
    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "autocomplete": "current-password",
                "enterkeyhint": "done",
            }
        ),
    )


class StyledPasswordChangeForm(PasswordChangeForm):
    """Password change form shared by all four roles."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].widget.attrs.update(
            {
                "class": "form-control",
                "autocomplete": "current-password",
                "enterkeyhint": "next",
            }
        )
        self.fields["new_password1"].widget.attrs.update(
            {
                "class": "form-control",
                "autocomplete": "new-password",
                "enterkeyhint": "next",
            }
        )
        self.fields["new_password2"].widget.attrs.update(
            {
                "class": "form-control",
                "autocomplete": "new-password",
                "enterkeyhint": "done",
            }
        )
