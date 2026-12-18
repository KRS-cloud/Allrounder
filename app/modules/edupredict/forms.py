from flask_wtf import FlaskForm
from wtforms import FloatField, IntegerField, StringField, SubmitField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, Regexp


class RecordForm(FlaskForm):
    subject_name = StringField("Subject name", validators=[DataRequired(), Length(max=120)],
                               render_kw={"placeholder": "e.g. Machine Learning"})
    subject_code = StringField("Subject code", validators=[Optional(), Length(max=30)])
    semester = IntegerField("Semester", validators=[DataRequired(), NumberRange(1, 12)])
    credits = FloatField("Credits", default=3, validators=[DataRequired(), NumberRange(0.5, 30)])
    internal_marks = FloatField("Internal marks", validators=[Optional(), NumberRange(0, 1000)])
    internal_max = FloatField("Internal out of", default=30, validators=[DataRequired(), NumberRange(1, 1000)])
    external_marks = FloatField("External (final exam) marks", validators=[Optional(), NumberRange(0, 1000)])
    external_max = FloatField("External out of", default=70, validators=[DataRequired(), NumberRange(1, 1000)])
    assignment_marks = FloatField("Assignment marks", validators=[Optional(), NumberRange(0, 1000)])
    assignment_max = FloatField("Assignment out of", validators=[Optional(), NumberRange(1, 1000)])
    attendance = FloatField("Attendance %", validators=[Optional(), NumberRange(0, 100)])
    academic_year = StringField("Academic year", validators=[Optional(), Regexp(r"^\d{4}-\d{2}$", message="Use the form 2025-26")],
                                render_kw={"placeholder": "2025-26"})
    submit = SubmitField("Save")

    def validate(self, extra_validators=None):
        ok = super().validate(extra_validators)
        for marks, maximum in ((self.internal_marks, self.internal_max), (self.external_marks, self.external_max),
                               (self.assignment_marks, self.assignment_max)):
            if marks.data is not None and maximum.data and marks.data > maximum.data:
                marks.errors.append(f"Cannot be more than {maximum.data:g}.")
                ok = False
        if self.assignment_marks.data is not None and not self.assignment_max.data:
            self.assignment_max.errors.append("Enter the maximum assignment marks.")
            ok = False
        if self.internal_marks.data is None and self.external_marks.data is None and self.assignment_marks.data is None:
            self.internal_marks.errors.append("Enter at least one set of marks.")
            ok = False
        return ok
