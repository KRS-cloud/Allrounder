"""Where uploaded files live on disk.

Layout: <UPLOAD_FOLDER>/<student_id>/<random-hex>.<ext>
The random name means the original file name is never used as a path
(no path tricks like ../../etc/passwd), and names cannot be guessed."""
import os
import secrets

from flask import current_app


def _student_dir(base: str, student_id: int) -> str:
    path = os.path.join(base, str(int(student_id)))
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def new_stored_name(ext: str) -> str:
    return f"{secrets.token_hex(16)}.{ext}"


def file_path(student_id: int, stored_name: str) -> str:
    base = os.path.abspath(current_app.config["UPLOAD_FOLDER"])
    path = os.path.abspath(os.path.join(base, str(int(student_id)), stored_name))
    if not path.startswith(base + os.sep):  # defence in depth
        raise ValueError("Invalid storage path")
    return path


def save_file(student_id: int, stored_name: str, data: bytes) -> str:
    _student_dir(current_app.config["UPLOAD_FOLDER"], student_id)
    path = file_path(student_id, stored_name)
    with open(path, "xb") as fh:  # "x" = never overwrite an existing file
        fh.write(data)
    os.chmod(path, 0o600)
    return path


def embedding_path(student_id: int, document_id: int) -> str:
    folder = _student_dir(current_app.config["EMBEDDINGS_FOLDER"], student_id)
    return os.path.join(folder, f"{int(document_id)}.npy")


def delete_document_files(student_id: int, stored_name: str, document_id: int):
    """Remove the uploaded file and its embeddings from disk."""
    for path in (file_path(student_id, stored_name),
                 os.path.join(current_app.config["EMBEDDINGS_FOLDER"], str(int(student_id)),
                              f"{int(document_id)}.npy")):
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
