from flask_wtf import FlaskForm
from wtforms import PasswordField, SelectChoice, SelectField, StringField
from wtforms.validators import DataRequired, EqualTo, Length


class LoginForm(FlaskForm):
    identity = StringField(
        "Email atau NIM",
        validators=[DataRequired(), Length(max=120)],
        render_kw={"autocomplete": "username", "placeholder": "Masukkan email atau NIM"},
    )
    password = PasswordField(
        "Kata sandi",
        validators=[DataRequired()],
        render_kw={"autocomplete": "current-password", "placeholder": "Masukkan kata sandi"},
    )


class AccountForm(FlaskForm):
    name = StringField(
        "Nama lengkap",
        validators=[DataRequired(), Length(max=100)],
        render_kw={"placeholder": "Nama lengkap pengguna"},
    )
    identity = StringField(
        "Email atau NIM",
        validators=[DataRequired(), Length(max=120)],
        render_kw={"placeholder": "nama@kampus.ac.id atau NIM"},
    )
    role = SelectField(
        "Role akun",
        choices=[
            SelectChoice("mahasiswa", "Mahasiswa"),
            SelectChoice("dosen", "Dosen"),
            SelectChoice("penjual", "Penjual"),
        ],
        validators=[DataRequired()],
    )
    password = PasswordField(
        "Kata sandi",
        validators=[DataRequired(), Length(min=10, message="Gunakan minimal 10 karakter.")],
        render_kw={"autocomplete": "new-password"},
    )
    password_confirm = PasswordField(
        "Ulangi kata sandi",
        validators=[DataRequired(), EqualTo("password", message="Kata sandi tidak sama.")],
        render_kw={"autocomplete": "new-password"},
    )
    tenant_name = StringField(
        "Nama kios",
        validators=[Length(max=100)],
        render_kw={"placeholder": "Contoh: Warung Bu Siti"},
    )
    tenant_location = StringField(
        "Lokasi kios",
        validators=[Length(max=150)],
        render_kw={"placeholder": "Contoh: Blok A-1"},
    )

    def validate(self, extra_validators=None):
        if not super().validate(extra_validators=extra_validators):
            return False
        if self.role.data == "penjual":
            valid = True
            if not self.tenant_name.data.strip():
                self.tenant_name.errors.append("Nama kios wajib diisi untuk role penjual.")
                valid = False
            if not self.tenant_location.data.strip():
                self.tenant_location.errors.append("Lokasi kios wajib diisi untuk role penjual.")
                valid = False
            return valid
        return True
