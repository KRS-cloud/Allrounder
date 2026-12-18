# EduPath AI diagrams

These diagrams use Mermaid. GitHub shows them as pictures automatically. To put them in a Word/PDF report,
paste each block into https://mermaid.live and download the PNG or SVG.

## 1. System architecture

```mermaid
flowchart TB
    U[Student / Admin browser<br/>Bootstrap + Chart.js + motion CSS] -->|HTTPS| F[Flask app<br/>blueprints + Flask-Login + CSRF + rate limits]
    subgraph Modules
        D[DocuMind AI<br/>upload, parse, chunk, search, RAG, summary, quiz]
        E[EduPredict<br/>marks, SGPA/CGPA, ML risk and score prediction]
        C[CareerMap AI<br/>resume parser, skills, career match, skill gap, roadmap]
        A[Admin<br/>totals only]
    end
    F --> D & E & C & A
    D & E & C --> I[Intelligence engine<br/>snapshot + cross-module next steps + report]
    D --> FS[(Private file storage<br/>instance/uploads/&lt;student&gt;)]
    D --> V[(TF-IDF or Sentence-Transformer<br/>vectors + FAISS)]
    E --> M[(Trained scikit-learn models<br/>ml/edupredict/models)]
    D -. optional .-> L[Claude LLM API<br/>only with ANTHROPIC_API_KEY]
    C -. optional .-> L
    D & E & C & I & A --> DB[(PostgreSQL or SQLite<br/>SQLAlchemy + Alembic)]
```

## 2. Use case diagram

```mermaid
flowchart LR
    S((Student))
    AD((Admin))
    S --- UC1[Register / log in]
    S --- UC2[Edit profile, change password, export or delete data]
    S --- UC3[Upload notes and resume]
    S --- UC4[Summary, quiz, flashcards]
    S --- UC5[Ask questions about my documents]
    S --- UC6[Enter marks, see SGPA/CGPA and predictions]
    S --- UC7[See career matches and skill gap]
    S --- UC8[Follow roadmap and tick tasks]
    S --- UC9[View dashboard next steps and development report]
    AD --- UA1[See platform totals]
    AD --- UA2[Disable or enable accounts]
    AD --- UA3[Edit or hide career profiles]
```

## 3. ER diagram (database)

```mermaid
erDiagram
    users ||--o| student_profiles : has
    users ||--o{ documents : uploads
    documents ||--o{ document_chunks : "split into"
    users ||--o{ ai_analysis_history : owns
    documents ||--o{ ai_analysis_history : "source of"
    users ||--o{ subjects : studies
    subjects ||--o| academic_records : "marks for"
    users ||--o{ student_skills : has
    skills ||--o{ student_skills : "is"
    users ||--o{ resumes : uploads
    documents ||--o| resumes : "file of"
    users ||--o{ career_recommendations : gets
    career_profiles ||--o{ career_recommendations : "matched in"
    users ||--o{ learning_roadmaps : follows
    career_profiles ||--o{ learning_roadmaps : "goal of"
    learning_roadmaps ||--o{ learning_progress : "tasks"

    users {
        int id PK
        string name
        string email UK
        string password_hash
        string role
        bool is_disabled
    }
    student_profiles {
        int id PK
        int user_id FK
        string college
        string branch
        int current_semester
        string interests
    }
    documents {
        int id PK
        int student_id FK
        string original_name
        string stored_name
        string file_type
        string sha256
        string processing_status
        json keywords
    }
    document_chunks {
        int id PK
        int document_id FK
        int chunk_index
        text chunk_text
        int page_number
    }
    ai_analysis_history {
        int id PK
        int student_id FK
        string module_name
        string analysis_type
        string method
        json result
    }
    subjects {
        int id PK
        int student_id FK
        string subject_name
        int semester
        int credits
    }
    academic_records {
        int id PK
        int subject_id FK
        float internal_marks
        float external_marks
        float attendance
    }
    skills {
        int id PK
        string skill_name UK
        string category
        json aliases
    }
    student_skills {
        int id PK
        int student_id FK
        int skill_id FK
        int proficiency_level
        string evidence_source
    }
    career_profiles {
        int id PK
        string career_name UK
        json required_skills
        json stages
        bool is_active
    }
    resumes {
        int id PK
        int student_id FK
        int document_id FK
        json extracted_data
    }
    career_recommendations {
        int id PK
        int student_id FK
        int career_id FK
        float matching_score
        json explanation
    }
    learning_roadmaps {
        int id PK
        int student_id FK
        int career_id FK
        json roadmap_data
        bool is_active
    }
    learning_progress {
        int id PK
        int roadmap_id FK
        string task_name
        bool completion_status
    }
```

## 4. Sequence: asking a question about your documents (RAG)

```mermaid
sequenceDiagram
    actor S as Student
    participant R as Flask route /documind/ask
    participant Ret as Retrieval (TF-IDF or FAISS)
    participant DB as Database
    participant L as Claude LLM (optional)
    S->>R: question
    R->>DB: load chunks WHERE student_id = me
    R->>Ret: rank chunks by similarity
    Ret-->>R: top chunks + scores
    alt best score below threshold
        R-->>S: "Not found in your documents"
    else LLM key set
        R->>L: question + numbered sources only
        L-->>R: answer with [S1] citations
        R-->>S: answer + sources (labelled "AI model")
    else no LLM
        R-->>S: best matching sentences + sources (labelled "Extractive")
    end
    R->>DB: save to ai_analysis_history
```

## 5. Sequence: dashboard next steps (intelligence engine)

```mermaid
sequenceDiagram
    actor S as Student
    participant D as /dashboard
    participant I as intelligence.snapshot()
    participant E as EduPredict analyse + ML model
    participant C as CareerMap recommend + skill_gap
    participant Doc as Documents
    S->>D: open dashboard
    D->>I: snapshot(student)
    I->>E: marks, SGPA/CGPA, risk predictions
    I->>C: career scores, missing skills, roadmaps
    I->>Doc: ready documents and keywords
    I-->>D: one combined snapshot
    D->>I: suggestions(snapshot)
    I-->>D: ranked steps, each with "why" and source modules
    D-->>S: dashboard with next steps, charts, career direction
```

## 6. Main classes

```mermaid
classDiagram
    class User {
        +id
        +name
        +email
        +role
        +is_disabled
        +set_password()
        +check_password()
        +is_admin
    }
    class Document {
        +id
        +student_id
        +stored_name
        +processing_status
        +keywords
    }
    class Predictor {
        +predict(internal_pct, past_failures)
    }
    class IntelligenceEngine {
        +snapshot(student)
        +suggestions(snap)
        +report(snap)
    }
    class CareerMatcher {
        +recommend(student)
        +skill_gap(student, career)
        +build_roadmap(student, career)
    }
    class ResumeParser {
        +parse_resume(text)
    }
    class Retrieval {
        +search(student_id, query)
    }
    User "1" --> "*" Document
    IntelligenceEngine ..> Predictor
    IntelligenceEngine ..> CareerMatcher
    IntelligenceEngine ..> Document
    CareerMatcher ..> ResumeParser
    Retrieval ..> Document
```
