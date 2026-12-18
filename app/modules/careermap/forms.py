from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileRequired
from wtforms import SelectField, SubmitField
from wtforms.validators import DataRequired


class ResumeForm(FlaskForm):
    file = FileField("Resume (PDF or DOCX)", validators=[FileRequired("Please choose your resume file.")])
    submit = SubmitField("Analyse resume")


class SkillForm(FlaskForm):
    skill_id = SelectField("Skill", coerce=int, validators=[DataRequired()])
    level = SelectField("Level", coerce=int, choices=[(1, "Beginner"), (2, "Intermediate"), (3, "Advanced")], default=1)
    submit = SubmitField("Save skill")
