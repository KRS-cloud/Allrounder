from datetime import date

from flask_wtf import FlaskForm
from wtforms import IntegerField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, Optional


class ProfileForm(FlaskForm):
    name = StringField("Full name", validators=[DataRequired(), Length(min=2, max=120)])
    college = StringField("College", validators=[Optional(), Length(max=200)])
    degree = StringField("Degree", validators=[Optional(), Length(max=100)],
                         render_kw={"placeholder": "e.g. B.Tech"})
    branch = StringField("Branch", validators=[Optional(), Length(max=100)],
                         render_kw={"placeholder": "e.g. CSE (AI & ML)"})
    current_semester = IntegerField("Current semester",
                                    validators=[Optional(), NumberRange(min=1, max=12)])
    graduation_year = IntegerField("Graduation year",
                                   validators=[Optional(), NumberRange(min=1990, max=date.today().year + 10)])
    interests = TextAreaField("Interests", validators=[Optional(), Length(max=500)],
                              render_kw={"placeholder": "Comma separated, e.g. Machine Learning, Web Development"})
    submit = SubmitField("Save profile")
