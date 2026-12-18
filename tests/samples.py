"""Build small real test documents in memory."""
import io
import zipfile

NOTES = [
    ("Introduction to Machine Learning",
     "Machine learning is a branch of artificial intelligence that lets computers learn patterns from data. "
     "Supervised learning uses labelled examples to train a model. Unsupervised learning finds structure in "
     "data without labels. Regression predicts a continuous value such as house prices."),
    ("Overfitting and Regularization",
     "Overfitting is a problem where a model memorises the training data and performs badly on new data. "
     "Regularization reduces overfitting by adding a penalty for large weights. Cross validation helps to "
     "estimate how well a model will generalise. Dropout is a regularization method used in neural networks."),
    ("Decision Trees",
     "A decision tree is a model that splits data into branches using simple questions about features. "
     "Random forest combines many decision trees to improve accuracy and reduce variance. Gradient boosting "
     "builds trees one after another so that each tree corrects the errors of the previous trees."),
]


def make_pdf():
    import pymupdf as fitz

    doc = fitz.open()
    for title, body in NOTES:
        page = doc.new_page()
        page.insert_text((72, 72), title, fontsize=20)
        page.insert_textbox(fitz.Rect(72, 100, 520, 700), body, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def make_docx():
    import docx

    d = docx.Document()
    for title, body in NOTES:
        d.add_heading(title, level=1)
        d.add_paragraph(body)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def make_pptx():
    from pptx import Presentation

    prs = Presentation()
    for title, body in NOTES:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = title
        slide.placeholders[1].text = body
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def make_txt():
    return "\n\n".join(f"{t}\n{b}" for t, b in NOTES).encode()


def make_docx_with_macro():
    buf = io.BytesIO(make_docx())
    out = io.BytesIO()
    with zipfile.ZipFile(buf) as src, zipfile.ZipFile(out, "w") as dst:
        for item in src.infolist():
            dst.writestr(item, src.read(item.filename))
        dst.writestr("word/vbaProject.bin", b"fake macro")
    return out.getvalue()


RESUME_SECTIONS = [
    ("PRIYA SHARMA", ["priya.sharma@example.com | +91 98765 43210 | github.com/priya-dev"]),
    ("Education", ["B.Tech in Computer Science (AI & ML), ABC Institute of Technology, 2023-2027, CGPA: 8.4/10",
                   "Class XII (HSC), 2023, 91%"]),
    ("Skills", ["Python, Java, SQL, Pandas, NumPy, Git, HTML, CSS, Communication"]),
    ("Projects", ["Movie recommender using Python and scikit-learn with cross validation",
                  "Sales dashboard built with Pandas and Matplotlib data visualization",
                  "Student portal using Flask and SQL with REST API"]),
    ("Experience", ["Machine learning intern at XYZ Labs: cleaned data with Pandas and trained models in Python"]),
    ("Certifications", ["Google Machine Learning Crash Course", "Python for Everybody"]),
]


def make_resume_docx():
    import docx

    d = docx.Document()
    for heading, lines in RESUME_SECTIONS:
        d.add_heading(heading, level=1)
        for line in lines:
            d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()
