"""Form data link. Validasi dasar di sini, aturan per type, folder & duplikat di access_entry_service."""

from flask_wtf import FlaskForm
from wtforms import SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional

from app.utils.constants import (
    MAX_ACCESS_NOTE_LENGTH,
    MAX_ADDRESS_LENGTH,
    MAX_TEXT_LENGTH,
    MAX_TITLE_LENGTH,
    MAX_URL_LENGTH,
    MAX_USERNAME_LENGTH,
    TYPE_LIST,
)

class AccessEntryForm(FlaskForm):
    """Form tambah/edit data link. Pilihan folder diisi dari route."""
    entry_type = SelectField("Type", choices=TYPE_LIST, validators=[DataRequired(message="Type is required")])
    # kosong = tanpa folder; folder boleh dipake atau nggak dicek di service
    category_id = SelectField("Folder", coerce=lambda value: int(value) if value not in (None, "") else None,
                              validate_choice=False, validators=[Optional()])
    title = StringField("Title", validators=[DataRequired(message="Title is required"), Length(max=MAX_TITLE_LENGTH)])
    url = StringField("URL", validators=[Optional(), Length(max=MAX_URL_LENGTH)])
    address = StringField("Address", validators=[Optional(), Length(max=MAX_ADDRESS_LENGTH)])
    # sengaja StringField, dicek angkanya di service biar pesannya bisa diatur sendiri
    port = StringField("Port", validators=[Optional(), Length(max=5)])
    username = StringField("Username", validators=[Optional(), Length(max=MAX_USERNAME_LENGTH)])
    access_note = TextAreaField("Access Note", validators=[Optional(), Length(max=MAX_ACCESS_NOTE_LENGTH)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=MAX_TEXT_LENGTH)])
