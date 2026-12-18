"""Database models. Each phase adds its own model files."""
from .academic import AcademicRecord, Subject
from .analysis import AIAnalysisHistory
from .career import (CareerProfile, CareerRecommendation, LearningProgress, LearningRoadmap, Resume,
                     Skill, StudentSkill)
from .document import Document, DocumentChunk
from .learning import ChapterContent, StudyPlan, StudyTask
from .student_profile import StudentProfile
from .user import User

__all__ = ["User", "StudentProfile", "Document", "DocumentChunk", "AIAnalysisHistory",
           "Subject", "AcademicRecord", "Skill", "StudentSkill", "CareerProfile", "Resume",
           "CareerRecommendation", "LearningRoadmap", "LearningProgress", "ChapterContent", "StudyPlan",
           "StudyTask"]
