from flask_wtf import FlaskForm
from wtforms import BooleanField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional


class DoubtForm(FlaskForm):
    question = TextAreaField("Your doubt", validators=[DataRequired(), Length(min=3, max=1500)],
                             render_kw={"rows": 4, "placeholder": "e.g. Why is the sky blue? / Solve x² - 5x + 6 = 0 / "
                                                                  "What is the difference between debit and credit?"})
    subject = StringField("Subject (optional)", validators=[Optional(), Length(max=120)],
                          render_kw={"placeholder": "e.g. Physics"})
    topic = StringField("Chapter or topic (optional)", validators=[Optional(), Length(max=200)])
    use_notes = BooleanField("Also look in my uploaded notes", default=True)
    submit = SubmitField("Solve my doubt")
