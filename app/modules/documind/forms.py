from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileRequired
from wtforms import SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional

from ...models.document import CATEGORIES

CATEGORY_CHOICES = [(c, c.replace("_", " ").title()) for c in CATEGORIES]


class UploadForm(FlaskForm):
    file = FileField("Document", validators=[FileRequired("Please choose a file.")])
    subject = StringField("Subject", validators=[Optional(), Length(max=120)],
                          render_kw={"placeholder": "e.g. Machine Learning"})
    category = SelectField("Category", choices=CATEGORY_CHOICES, default="notes")
    submit = SubmitField("Upload")


class QuestionForm(FlaskForm):
    question = TextAreaField("Your question", validators=[DataRequired(), Length(min=3, max=500)],
                             render_kw={"placeholder": "e.g. What is overfitting and how can it be reduced?",
                                        "rows": 2})
    document_id = SelectField("Search in", coerce=int, default=0)
    submit = SubmitField("Ask")


class ActionForm(FlaskForm):
    """Empty form: only carries the CSRF token for POST buttons (delete, generate)."""
    submit = SubmitField("Go")
