import os
import uuid

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    send_from_directory,
    flash
)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename


app = Flask(__name__)

# --------------------------------------------------
# Configuration
# --------------------------------------------------

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")

app.config["SECRET_KEY"] = "change-this-secret-key"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["SQLALCHEMY_DATABASE_URI"] = (
    "sqlite:///" + os.path.join(BASE_DIR, "documents.db")
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# Maximum upload size: 16 MB
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

# Allowed file extensions
ALLOWED_EXTENSIONS = {
    "pdf",
    "doc",
    "docx",
    "txt",
    "jpg",
    "jpeg",
    "png"
}

# Create uploads folder if it doesn't exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

db = SQLAlchemy(app)


# --------------------------------------------------
# Database Model
# --------------------------------------------------

class Document(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    filename = db.Column(db.String(300), nullable=False, unique=True)


# Create database tables
with app.app_context():
    db.create_all()


# --------------------------------------------------
# Helper Functions
# --------------------------------------------------

def allowed_file(filename):
    """Check whether the uploaded file has an allowed extension."""
    if not filename or "." not in filename:
        return False

    # Safely extract extension
    parts = filename.rsplit(".", 1)
    if len(parts) != 2:
        return False
    
    extension = parts[1].lower()
    return extension in ALLOWED_EXTENSIONS


# --------------------------------------------------
# Main Page / Search
# --------------------------------------------------

@app.route("/")
def index():
    search_query = request.args.get("search", "").strip()

    if search_query:
        docs = (
            Document.query
            .filter(Document.title.ilike(f"%{search_query}%"))
            .order_by(Document.id.desc())
            .all()
        )
    else:
        docs = Document.query.order_by(Document.id.desc()).all()

    return render_template(
        "index.html",
        docs=docs,
        search_query=search_query
    )


# --------------------------------------------------
# Upload Route
# --------------------------------------------------

@app.route("/upload", methods=["POST"])
def upload_file():

    title = request.form.get("title", "").strip()
    file = request.files.get("file")

    # Validate title
    if not title:
        flash("Please enter a document title.", "error")
        return redirect(url_for("index"))

    if len(title) > 150:
        flash("Document title must be 150 characters or less.", "error")
        return redirect(url_for("index"))

    # Validate file
    if not file or not file.filename:
        flash("Please select a file.", "error")
        return redirect(url_for("index"))

    # Validate extension
    if not allowed_file(file.filename):
        flash(
            "Invalid file type. Allowed: PDF, DOC, DOCX, TXT, JPG, JPEG, PNG.",
            "error"
        )
        return redirect(url_for("index"))

    # Clean original filename
    original_filename = secure_filename(file.filename)

    if not original_filename:
        flash("Invalid filename.", "error")
        return redirect(url_for("index"))

    # Get extension safely
    parts = original_filename.rsplit(".", 1)
    if len(parts) != 2:
        flash("Invalid filename format.", "error")
        return redirect(url_for("index"))
    
    extension = parts[1].lower()

    # Generate unique filename
    unique_filename = f"{uuid.uuid4().hex}.{extension}"

    filepath = os.path.join(
        app.config["UPLOAD_FOLDER"],
        unique_filename
    )

    try:
        # Save file
        file.save(filepath)

        # Save database record
        new_doc = Document(
            title=title,
            filename=unique_filename
        )

        db.session.add(new_doc)
        db.session.commit()

        flash("Document uploaded successfully.", "success")

    except Exception as e:
        # Remove file if database operation fails
        if os.path.exists(filepath):
            os.remove(filepath)

        db.session.rollback()

        app.logger.error(f"Upload error: {e}")

        flash("An error occurred while uploading the document.", "error")

    return redirect(url_for("index"))


# --------------------------------------------------
# View File
# --------------------------------------------------

@app.route("/view/<filename>")
def view_file(filename):

    safe_filename = secure_filename(filename)

    if safe_filename != filename:
        return "Invalid filename.", 400

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        safe_filename
    )


# --------------------------------------------------
# Download File
# --------------------------------------------------

@app.route("/download/<filename>")
def download_file(filename):

    safe_filename = secure_filename(filename)

    if safe_filename != filename:
        return "Invalid filename.", 400

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        safe_filename,
        as_attachment=True
    )


# --------------------------------------------------
# Delete File
# --------------------------------------------------

@app.route("/delete/<int:doc_id>", methods=["POST"])
def delete_file(doc_id):

    doc = db.session.get(Document, doc_id)

    if doc is None:
        flash("Document not found.", "error")
        return redirect(url_for("index"))

    filepath = os.path.join(
        app.config["UPLOAD_FOLDER"],
        doc.filename
    )

    try:
        # Delete physical file
        if os.path.isfile(filepath):
            os.remove(filepath)

        # Delete database record
        db.session.delete(doc)
        db.session.commit()

        flash("Document deleted successfully.", "success")

    except Exception as e:
        db.session.rollback()

        app.logger.error(f"Delete error: {e}")

        flash("An error occurred while deleting the document.", "error")

    return redirect(url_for("index"))


# --------------------------------------------------
# 404 Error
# --------------------------------------------------

@app.errorhandler(404)
def page_not_found(error):
    return "Page not found.", 404


# --------------------------------------------------
# File Too Large Error
# --------------------------------------------------

@app.errorhandler(413)
def file_too_large(error):
    flash("File is too large. Maximum allowed size is 16 MB.", "error")
    return redirect(url_for("index"))


# --------------------------------------------------
# Run Application
# --------------------------------------------------

if __name__ == "__main__":
    app.run(debug=True)
