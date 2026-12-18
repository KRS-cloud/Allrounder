from datetime import date

from flask_wtf import FlaskForm
from wtforms import IntegerField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, Optional


from ..modules.syllabus.catalog import BOARDS, STREAMS, track_choices

LEVELS = [("college", "College / university"), ("school", "School (Class 1-12)")]


def _int_or_none(value):
    return int(value) if value not in (None, "", "None") else None


class ProfileForm(FlaskForm):
    name = StringField("Full name", validators=[DataRequired(), Length(min=2, max=120)])
    education_level = SelectField("I study in", choices=LEVELS, default="college", validate_choice=False)
    college = StringField("School or college name", validators=[Optional(), Length(max=200)])
    board = SelectField("Board", choices=[("", "Choose board")] + [(b, b) for b in BOARDS], validators=[Optional()],
                        default="", validate_choice=False)
    class_level = SelectField("Class", coerce=_int_or_none, validators=[Optional()], validate_choice=False,
                              choices=[("", "Choose class")] + [(i, f"Class {i}") for i in range(1, 13)])
    stream = SelectField("Stream (Class 11-12)", choices=[("", "Not applicable")] + [(s, s) for s in STREAMS],
                         validators=[Optional()], default="", validate_choice=False)
    syllabus_track = SelectField("My syllabus", validators=[Optional()],
                                 choices=[("", "Choose automatically")] + track_choices(), default="", validate_choice=False)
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
