from datetime import date, timedelta

from flask_wtf import FlaskForm
from wtforms import DateField, FloatField, SelectMultipleField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, ValidationError
from wtforms.widgets import CheckboxInput, ListWidget

MAX_DAYS = 366


class MultiCheckboxField(SelectMultipleField):
    widget = ListWidget(prefix_label=False)
    option_widget = CheckboxInput()


class PlanForm(FlaskForm):
    title = StringField("Plan name", validators=[DataRequired(), Length(max=160)],
                        render_kw={"placeholder": "e.g. Half-yearly exams"})
    start_date = DateField("Start date", validators=[DataRequired()], default=date.today)
    exam_date = DateField("Exam date", validators=[DataRequired()], default=lambda: date.today() + timedelta(days=30))
    hours_per_day = FloatField("Study hours per day", validators=[DataRequired(), NumberRange(min=0.5, max=16)],
                               default=2)
    subjects = MultiCheckboxField("Subjects from my syllabus (all chapters are added)", choices=[], validators=[Optional()])
    extra_topics = TextAreaField("Other topics (optional, one per line, like “Physics: Optics”)",
                                 validators=[Optional(), Length(max=5000)], render_kw={"rows": 4})
    submit = SubmitField("Make my plan")

    def validate_exam_date(self, field):
        if self.start_date.data and field.data:
            if field.data <= self.start_date.data:
                raise ValidationError("The exam date must be after the start date.")
            if (field.data - self.start_date.data).days > MAX_DAYS:
                raise ValidationError("Plans can be at most one year long.")
