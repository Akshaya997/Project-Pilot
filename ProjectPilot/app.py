from flask import Flask, render_template, request, redirect, session, send_file
import io
import secrets
from datetime import datetime, timedelta
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer,PageBreak
from reportlab.lib.enums import TA_CENTER
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
import re
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
import mysql.connector
from config import DB_CONFIG

from app.services.ai_service import (
    analyze_project,
    generate_requirements,
    generate_tasks,
    generate_architecture,
    generate_database_design,
    generate_code_draft,
    generate_test_cases,
    review_and_refine,
    generate_documentation
)


app = Flask(
    __name__,
    template_folder="app/templates",
    static_folder="app/static"
)
app.secret_key = "projectpilot-secret-key"


# =========================================================
# AI ERROR HANDLER
# =========================================================

def handle_ai_error(e):
    error_message = str(e)

    if "429" in error_message or "RESOURCE_EXHAUSTED" in error_message:
        return """
        <div style="
            font-family: Arial, sans-serif;
            max-width: 700px;
            margin: 80px auto;
            padding: 35px;
            background: #ffffff;
            border-radius: 16px;
            box-shadow: 0 8px 30px rgba(0,0,0,0.08);
            text-align: center;
        ">

            <h2 style="color:#1d4ed8;">
                AI Quota Temporarily Unavailable
            </h2>

            <p style="color:#475569; line-height:1.7;">
                Gemini free-tier API quota has been reached.
                Please try again later when the quota becomes available.
            </p>

            <p style="color:#64748b; line-height:1.7;">
                Your ProjectPilot project and existing AI outputs
                are safely saved in the database.
            </p>

            <a href="/dashboard"
               style="
                    display:inline-block;
                    margin-top:20px;
                    padding:12px 22px;
                    background:#2563eb;
                    color:white;
                    text-decoration:none;
                    border-radius:8px;
                    font-weight:600;
               ">
                Back to Dashboard
            </a>

        </div>
        """

    if "503" in error_message:
        return """
        <div style="
            font-family: Arial, sans-serif;
            max-width: 700px;
            margin: 80px auto;
            padding: 35px;
            background: #ffffff;
            border-radius: 16px;
            box-shadow: 0 8px 30px rgba(0,0,0,0.08);
            text-align: center;
        ">

            <h2 style="color:#d97706;">
                AI Service Temporarily Busy
            </h2>

            <p style="color:#475569; line-height:1.7;">
                The AI service is temporarily busy.
                Please try again after some time.
            </p>

            <a href="/dashboard"
               style="
                    display:inline-block;
                    margin-top:20px;
                    padding:12px 22px;
                    background:#2563eb;
                    color:white;
                    text-decoration:none;
                    border-radius:8px;
                    font-weight:600;
               ">
                Back to Dashboard
            </a>

        </div>
        """

    return f"""
    <div style="
        font-family: Arial, sans-serif;
        max-width: 700px;
        margin: 80px auto;
        padding: 35px;
        background: #ffffff;
        border-radius: 16px;
        box-shadow: 0 8px 30px rgba(0,0,0,0.08);
    ">

        <h2 style="color:#dc2626;">
            AI Generation Error
        </h2>

        <p style="color:#475569;">
            {error_message}
        </p>

        <a href="/dashboard"
           style="
                display:inline-block;
                margin-top:20px;
                padding:12px 22px;
                background:#2563eb;
                color:white;
                text-decoration:none;
                border-radius:8px;
                font-weight:600;
           ">
            Back to Dashboard
        </a>

    </div>
    """

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():

    if request.method == "POST":

        email = request.form.get("email", "").strip()

        if not email:
            return render_template(
                "forgot_password.html",
                error="Please enter your email."
            )

        try:
            connection = mysql.connector.connect(**DB_CONFIG)
            cursor = connection.cursor(dictionary=True)

            cursor.execute(
                """
                SELECT id, email
                FROM users
                WHERE email = %s
                """,
                (email,)
            )

            user = cursor.fetchone()

            if not user:
                cursor.close()
                connection.close()

                return render_template(
                    "forgot_password.html",
                    error="Email address not found."
                )

            # Generate secure reset token
            reset_token = secrets.token_urlsafe(32)

            # Token valid for 15 minutes
            expires_at = datetime.now() + timedelta(minutes=15)

            cursor.execute(
                """
                INSERT INTO password_resets
                (user_id, reset_token, expires_at)
                VALUES (%s, %s, %s)
                """,
                (
                    user["id"],
                    reset_token,
                    expires_at
                )
            )

            connection.commit()

            cursor.close()
            connection.close()

            reset_link = f"/reset-password/{reset_token}"

            return render_template(
                "forgot_password.html",
                success="Email verified. Your password reset link is ready.",
                reset_link=reset_link
            )

        except Exception as e:
            return f"Forgot Password Error: {e}"

    return render_template("forgot_password.html")

@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):

    try:
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT id, user_id, expires_at
            FROM password_resets
            WHERE reset_token = %s
            """,
            (token,)
        )

        reset_data = cursor.fetchone()

        if not reset_data:
            cursor.close()
            connection.close()

            return render_template(
                "reset_password.html",
                error="Invalid or expired reset link."
            )

        if datetime.now() > reset_data["expires_at"]:
            cursor.close()
            connection.close()

            return render_template(
                "reset_password.html",
                error="This reset link has expired."
            )

        if request.method == "POST":

            password = request.form.get("password", "")
            confirm_password = request.form.get("confirm_password", "")

            if not password:
                cursor.close()
                connection.close()

                return render_template(
                    "reset_password.html",
                    error="Please enter a new password."
                )

            if not confirm_password:
                cursor.close()
                connection.close()

                return render_template(
                    "reset_password.html",
                    error="Please confirm your new password."
                )

            if password != confirm_password:
                cursor.close()
                connection.close()

                return render_template(
                    "reset_password.html",
                    error="Passwords do not match."
                )

            cursor.execute(
                """
                UPDATE users
                SET password = %s
                WHERE id = %s
                """,
                (password, reset_data["user_id"])
            )

            cursor.execute(
                """
                DELETE FROM password_resets
                WHERE id = %s
                """,
                (reset_data["id"],)
            )

            connection.commit()

            cursor.close()
            connection.close()

            return render_template(
                "reset_password.html",
                success="Password reset successfully. You can now login."
            )

        cursor.close()
        connection.close()

        return render_template("reset_password.html")

    except Exception as e:
        return f"Reset Password Error: {e}"
    
# =========================================================
# LOGIN
# =========================================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        # Email validation
        if not email:
            return render_template(
                "login.html",
                error="Please enter your email.",
                email=email
            )

        # Password validation
        if not password:
            return render_template(
                "login.html",
                error="Please enter your password.",
                email=email
            )

        try:

            connection = mysql.connector.connect(**DB_CONFIG)

            cursor = connection.cursor(dictionary=True)

            cursor.execute(
                """
                SELECT id, name, email, password, role
                FROM users
                WHERE email = %s
                """,
                (email,)
            )

            user = cursor.fetchone()

            cursor.close()
            connection.close()

            # Invalid email or password
            if not user or user["password"] != password:

                return render_template(
                    "login.html",
                    error="Invalid email or password.",
                    email=email
                )

            # Successful login
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["user_email"] = user["email"]
            return redirect("/dashboard")

        except Exception as e:

            return f"Login Error: {e}"

    return render_template("login.html")

# =========================================================
# HOME
# =========================================================

@app.route("/")
def home():

    try:

        connection = mysql.connector.connect(**DB_CONFIG)

        if connection.is_connected():

            connection.close()

            return render_template("index.html")

    except Exception as e:

        return f"Application Error: {e}"


# =========================================================
# CREATE PROJECT
# =========================================================

@app.route("/create-project", methods=["POST"])
def create_project():

    if "user_id" not in session:
        return redirect("/login")

    try:

        title = request.form["projectTitle"]
        goal = request.form["projectGoal"]

        connection = mysql.connector.connect(**DB_CONFIG)

        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO projects
            (user_id, project_title, project_goal)
            VALUES (%s, %s, %s)
            """,
            (session["user_id"], title, goal)
        )

        connection.commit()

        cursor.close()
        connection.close()

        return render_template(
            "dashboard.html",
            projects=[]
        )

    except Exception as e:

        return f"Project Creation Error: {e}"

# =========================================================
# DASHBOARD
# =========================================================

@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect("/login")

    try:

        connection = mysql.connector.connect(**DB_CONFIG)

        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT
                id,
                project_title,
                project_goal,
                status,
                progress,
                created_at
            FROM projects
            WHERE user_id = 1
            ORDER BY created_at DESC
            """
        )

        projects = cursor.fetchall()

        cursor.close()
        connection.close()

        return render_template(
            "dashboard.html",
            projects=projects
        )

    except Exception as e:

        return f"Dashboard Error: {e}"

@app.route("/my_projects")
def my_projects():
    if "user_id" not in session:
         return redirect("/login")
    try:
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT id, project_title, project_goal, status, created_at
            FROM projects
            WHERE user_id = 1
            ORDER BY created_at DESC
            """
        )

        projects = cursor.fetchall()

        cursor.close()
        connection.close()

        return render_template("my_projects.html", projects=projects)

    except Exception as e:
        return f"My Projects Error: {e}"

@app.route("/ai-outputs")
def ai_outputs():
    if "user_id" not in session:
        return redirect("/login")

    try:

        connection = mysql.connector.connect(**DB_CONFIG)

        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT
                id,
                project_id,
                output_type,
                created_at
            FROM ai_outputs
            ORDER BY created_at DESC
            """
        )

        outputs = cursor.fetchall()

        cursor.close()
        connection.close()

        return render_template(
            "ai_outputs_list.html",
            outputs=outputs
        )

    except Exception as e:

        return f"AI Outputs Error: {e}"

@app.route("/ai-output/<int:output_id>")
def view_ai_output(output_id):
    if "user_id" not in session:
        return redirect("/login")

    conn = mysql.connector.connect(**DB_CONFIG)

    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT ao.*, p.project_title
        FROM ai_outputs ao
        JOIN projects p ON ao.project_id = p.id
        WHERE ao.id = %s
    """, (output_id,))

    output = cursor.fetchone()

    cursor.close()
    conn.close()

    if not output:
        return "AI output not found"

    project = {
        "id": output["project_id"],
        "project_title": output["project_title"]
    }

    return render_template(
        "ai_output.html",
        output_type=output["output_type"],
        content=output["content"],
        project=project
    )
# =========================================================
# PROJECT WORKSPACE
# =========================================================

@app.route("/project/<int:project_id>")
def project_workspace(project_id):

    if "user_id" not in session:
        return redirect("/login")

    try:

        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor(dictionary=True)

        # -----------------------------------------
        # Get Project
        # -----------------------------------------

        cursor.execute(
            """
            SELECT
                id,
                project_title,
                project_goal,
                status,
                progress,
                created_at
            FROM projects
            WHERE id = %s
            AND user_id = %s
            """,
            (project_id, session["user_id"])
        )

        project = cursor.fetchone()

        if not project:
            cursor.close()
            connection.close()
            return "Project not found!"

        # -----------------------------------------
        # Get AI Generated Outputs
        # -----------------------------------------

        cursor.execute(
            """
            SELECT
                id,
                output_type,
                content,
                created_at
            FROM ai_outputs
            WHERE project_id = %s
            ORDER BY id ASC
            """,
            (project_id,)
        )

        ai_outputs = cursor.fetchall()

        cursor.close()
        connection.close()

        # -----------------------------------------
        # Open Workspace
        # -----------------------------------------

        return render_template(
            "project_workspace.html",
            project=project,
            ai_outputs=ai_outputs
        )

    except Exception as e:

        return f"Project Workspace Error: {e}"

# =========================================================
# SAVE AI OUTPUT
# =========================================================

def save_ai_output(project_id, output_type, content):

    connection = mysql.connector.connect(**DB_CONFIG)

    cursor = connection.cursor()

    cursor.execute(
        """
        INSERT INTO ai_outputs
        (project_id, output_type, content)
        VALUES (%s, %s, %s)
        """,
        (
            project_id,
            output_type,
            content
        )
    )

    connection.commit()

    cursor.close()
    connection.close()


# =========================================================
# GET PROJECT
# =========================================================

def get_project(project_id):

    connection = mysql.connector.connect(**DB_CONFIG)

    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT
            id,
            project_title,
            project_goal,
            status,
            created_at
        FROM projects
        WHERE id = %s
        AND user_id = 1
        """,
        (project_id,)
    )

    project = cursor.fetchone()

    cursor.close()
    connection.close()

    return project


# =========================================================
# 01. PROJECT ANALYSIS
# =========================================================

@app.route(
    "/generate-analysis/<int:project_id>",
    methods=["POST"]
)
def generate_project_analysis(project_id):

    try:

        project = get_project(project_id)

        if not project:

            return "Project not found!"

        analysis = analyze_project(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Project Analysis",
            analysis
        )

        return render_template(
            "ai_output.html",
            project=project,
            output_type="Project Analysis",
            content=analysis
        )

    except Exception as e:

        return handle_ai_error(e)


# =========================================================
# 02. REQUIREMENT GENERATION
# =========================================================

@app.route(
    "/generate-requirements/<int:project_id>",
    methods=["POST"]
)
def generate_project_requirements(project_id):

    try:

        project = get_project(project_id)

        if not project:

            return "Project not found!"

        requirements = generate_requirements(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Requirements",
            requirements
        )

        return render_template(
            "ai_output.html",
            project=project,
            output_type="Requirements",
            content=requirements
        )

    except Exception as e:

        return handle_ai_error(e)


# =========================================================
# 03. TASK DECOMPOSITION
# =========================================================

@app.route(
    "/generate-tasks/<int:project_id>",
    methods=["POST"]
)
def generate_project_tasks(project_id):

    try:

        project = get_project(project_id)

        if not project:

            return "Project not found!"

        tasks = generate_tasks(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Task Decomposition",
            tasks
        )

        return render_template(
            "ai_output.html",
            project=project,
            output_type="Task Decomposition",
            content=tasks
        )

    except Exception as e:

        return handle_ai_error(e)


# =========================================================
# 04. ARCHITECTURE DESIGN
# =========================================================

@app.route(
    "/generate-architecture/<int:project_id>",
    methods=["POST"]
)
def generate_project_architecture(project_id):

    try:

        project = get_project(project_id)

        if not project:

            return "Project not found!"

        architecture = generate_architecture(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Architecture Design",
            architecture
        )

        return render_template(
            "ai_output.html",
            project=project,
            output_type="Architecture Design",
            content=architecture
        )

    except Exception as e:

        return handle_ai_error(e)


# =========================================================
# 05. DATABASE DESIGN
# =========================================================

@app.route(
    "/generate-database/<int:project_id>",
    methods=["POST"]
)
def generate_project_database(project_id):

    try:

        project = get_project(project_id)

        if not project:

            return "Project not found!"

        database_design = generate_database_design(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Database Design",
            database_design
        )

        return render_template(
            "ai_output.html",
            project=project,
            output_type="Database Design",
            content=database_design
        )

    except Exception as e:

        return handle_ai_error(e)


# =========================================================
# 06. CODE DRAFT GENERATION
# =========================================================

@app.route(
    "/generate-code/<int:project_id>",
    methods=["POST"]
)
def generate_project_code(project_id):

    try:

        project = get_project(project_id)

        if not project:

            return "Project not found!"

        code_draft = generate_code_draft(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Code Draft",
            code_draft
        )

        return render_template(
            "ai_output.html",
            project=project,
            output_type="Code Draft",
            content=code_draft
        )

    except Exception as e:

        return handle_ai_error(e)


# =========================================================
# 07. TEST CASE GENERATION
# =========================================================

@app.route(
    "/generate-test-cases/<int:project_id>",
    methods=["POST"]
)
def generate_project_test_cases(project_id):

    try:

        project = get_project(project_id)

        if not project:

            return "Project not found!"

        test_cases = generate_test_cases(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Test Cases",
            test_cases
        )

        return render_template(
            "ai_output.html",
            project=project,
            output_type="Test Cases",
            content=test_cases
        )

    except Exception as e:

        return handle_ai_error(e)


# =========================================================
# 08. REVIEW & REFINEMENT
# =========================================================

@app.route(
    "/generate-review/<int:project_id>",
    methods=["POST"]
)
def generate_project_review(project_id):

    try:

        project = get_project(project_id)

        if not project:

            return "Project not found!"

        review = review_and_refine(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Review & Refinement",
            review
        )

        return render_template(
            "ai_output.html",
            project=project,
            output_type="Review & Refinement",
            content=review
        )

    except Exception as e:

        return handle_ai_error(e)


# =========================================================
# 09. DOCUMENTATION & FINAL REPORT
# =========================================================

@app.route(
    "/generate-documentation/<int:project_id>",
    methods=["POST"]
)
def generate_project_documentation(project_id):

    try:

        project = get_project(project_id)

        if not project:

            return "Project not found!"

        documentation = generate_documentation(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Documentation",
            documentation
        )

        return render_template(
            "ai_output.html",
            project=project,
            output_type="Documentation",
            content=documentation
        )

    except Exception as e:

        return handle_ai_error(e)


# =========================================================
# START AI DEVELOPMENT
# AUTONOMOUS 9-STAGE WORKFLOW
# =========================================================

@app.route(
    "/start-ai/<int:project_id>",
    methods=["POST"]
)

def start_ai(project_id):
    if "user_id" not in session:
        return redirect("/login")
    try:

        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor()

        cursor.execute(
            """
            UPDATE projects
            SET status = 'In Progress', progress = 0
            WHERE id = %s
            """,
            (project_id,)
        )

        connection.commit()
        cursor.close()
        connection.close()


        project = get_project(project_id)

        if not project:

            return "Project not found!"


        # -----------------------------------------
        # 01. Project Analysis
        # -----------------------------------------

        analysis = analyze_project(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Project Analysis",
            analysis
        )

        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor()

        cursor.execute(
            "UPDATE projects SET progress = 11 WHERE id = %s",
            (project_id,)
        )

        connection.commit()
        cursor.close()
        connection.close()


        # -----------------------------------------
        # 02. Requirement Generation
        # -----------------------------------------

        requirements = generate_requirements(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Requirements",
            requirements
        )
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor()

        cursor.execute(
            "UPDATE projects SET progress = 22 WHERE id = %s",
            (project_id,)
        )

        connection.commit()
        cursor.close()
        connection.close()


        # -----------------------------------------
        # 03. Task Decomposition
        # -----------------------------------------

        tasks = generate_tasks(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Task Decomposition",
            tasks
        )
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor()

        cursor.execute(
            "UPDATE projects SET progress = 33 WHERE id = %s",
            (project_id,)
        )

        connection.commit()
        cursor.close()
        connection.close()


        # -----------------------------------------
        # 04. Architecture Design
        # -----------------------------------------

        architecture = generate_architecture(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Architecture Design",
            architecture
        )
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor()

        cursor.execute(
            "UPDATE projects SET progress = 44 WHERE id = %s",
            (project_id,)
        )

        connection.commit()
        cursor.close()
        connection.close()


        # -----------------------------------------
        # 05. Database Design
        # -----------------------------------------

        database_design = generate_database_design(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Database Design",
            database_design
        )
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor()

        cursor.execute(
            "UPDATE projects SET progress = 56 WHERE id = %s",
            (project_id,)
        )

        connection.commit()
        cursor.close()
        connection.close()


        # -----------------------------------------
        # 06. Code Draft Generation
        # -----------------------------------------

        code_draft = generate_code_draft(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Code Draft",
            code_draft
        )
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor()

        cursor.execute(
            "UPDATE projects SET progress = 67 WHERE id = %s",
            (project_id,)
        )

        connection.commit()
        cursor.close()
        connection.close()


        # -----------------------------------------
        # 07. Test Case Generation
        # -----------------------------------------

        test_cases = generate_test_cases(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Test Cases",
            test_cases
        )
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor()

        cursor.execute(
            "UPDATE projects SET progress = 78 WHERE id = %s",
            (project_id,)
        )

        connection.commit()
        cursor.close()
        connection.close()


        # -----------------------------------------
        # 08. Review & Refinement
        # -----------------------------------------

        review = review_and_refine(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Review & Refinement",
            review
        )
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor()

        cursor.execute(
            "UPDATE projects SET progress = 89 WHERE id = %s",
            (project_id,)
        )

        connection.commit()
        cursor.close()
        connection.close()


        # -----------------------------------------
        # 09. Documentation
        # -----------------------------------------

        documentation = generate_documentation(
            project["project_title"],
            project["project_goal"]
        )

        save_ai_output(
            project_id,
            "Documentation",
            documentation
        )
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor()

        cursor.execute(
            """
            UPDATE projects
            SET progress = 100, status = 'Completed'
            WHERE id = %s
            """,
            (project_id,)
        )

        connection.commit()
        cursor.close()
        connection.close()


        # -----------------------------------------
        # Update Project Status
        # -----------------------------------------

        connection = mysql.connector.connect(**DB_CONFIG)

        cursor = connection.cursor()

        cursor.execute(
            """
            UPDATE projects
            SET status = %s
            WHERE id = %s
            """,
            (
                "Completed",
                project_id
            )
        )

        connection.commit()

        cursor.close()
        connection.close()


        # -----------------------------------------
        # All stages completed
        # -----------------------------------------

        return redirect(f"/project/{project_id}")

    except Exception as e:

     return handle_ai_error(e)

# =========================================================
# SETTINGS
# =========================================================
@app.route("/settings")
def settings():

    if "user_id" not in session:
        return redirect("/login")

    try:

        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor(dictionary=True)

        # Get user details

        cursor.execute(
            """
            SELECT id, name, email
            FROM users
            WHERE id = %s
            """,
            (session["user_id"],)
        )

        user = cursor.fetchone()

        if not user:
            cursor.close()
            connection.close()
            return redirect("/login")

        # Get user settings

        cursor.execute(
            """
            SELECT
                auto_save_outputs,
                sequential_ai,
                dark_mode,
                notifications
            FROM user_settings
            WHERE user_id = %s
            """,
            (session["user_id"],)
        )

        settings_data = cursor.fetchone()

        # Default settings for new users

        if settings_data:

            auto_save_outputs = bool(
                settings_data["auto_save_outputs"]
            )

            sequential_ai = bool(
                settings_data["sequential_ai"]
            )

            dark_mode = bool(
                settings_data["dark_mode"]
            )

            notifications = bool(
                settings_data["notifications"]
            )

        else:

            auto_save_outputs = True
            sequential_ai = True
            dark_mode = False
            notifications = True

        cursor.close()
        connection.close()

        return render_template(
            "settings.html",
            user=user,
            auto_save_outputs=auto_save_outputs,
            sequential_ai=sequential_ai,
            dark_mode=dark_mode,
            notifications=notifications
        )

    except Exception as e:

        return f"Settings Error: {e}"

@app.route("/update-name", methods=["POST"])
def update_name():

    if "user_id" not in session:
        return redirect("/login")

    new_name = request.form.get("new_name", "").strip()

    if not new_name:
        return redirect("/settings")

    try:
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor()

        cursor.execute(
            """
            UPDATE users
            SET name = %s
            WHERE id = %s
            """,
            (new_name, session["user_id"])
        )

        connection.commit()

        cursor.close()
        connection.close()

        session["user_name"] = new_name

        return redirect("/settings")

    except Exception as e:
        return f"Update Name Error: {e}"

@app.route("/update-email", methods=["POST"])
def update_email():

    if "user_id" not in session:
        return redirect("/login")

    new_email = request.form.get("new_email", "").strip()

    if not new_email:
        return redirect("/settings")

    try:
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor()

        cursor.execute(
            """
            UPDATE users
            SET email = %s
            WHERE id = %s
            """,
            (new_email, session["user_id"])
        )

        connection.commit()

        cursor.close()
        connection.close()

        session["user_email"] = new_email

        return redirect("/settings")

    except Exception as e:
        return f"Update Email Error: {e}"

@app.route("/change-password", methods=["POST"])
def change_password():

    if "user_id" not in session:
        return redirect("/login")

    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")

    if not current_password or not new_password or not confirm_password:
        return redirect("/settings")

    if new_password != confirm_password:
        return redirect("/settings")

    try:
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT password
            FROM users
            WHERE id = %s
            """,
            (session["user_id"],)
        )

        user = cursor.fetchone()

        if not user or user["password"] != current_password:
            cursor.close()
            connection.close()
            return redirect("/settings")

        cursor.execute(
            """
            UPDATE users
            SET password = %s
            WHERE id = %s
            """,
            (new_password, session["user_id"])
        )

        connection.commit()

        cursor.close()
        connection.close()

        return redirect("/settings")

    except Exception as e:
        return f"Change Password Error: {e}"

@app.route("/update-setting", methods=["POST"])
def update_setting():

    if "user_id" not in session:
        return {
            "success": False,
            "message": "Please login."
        }, 401

    try:

        data = request.get_json()

        setting = data.get("setting")
        value = data.get("value")

        if setting not in [
            "auto_save_outputs",
            "sequential_ai",
            "dark_mode",
            "notifications"
        ]:
            return {
                "success": False,
                "message": "Invalid setting."
            }, 400

        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor()

        # Check whether settings already exist for this user

        cursor.execute(
            """
            SELECT id
            FROM user_settings
            WHERE user_id = %s
            """,
            (session["user_id"],)
        )

        existing = cursor.fetchone()

        # If settings do not exist, create them

        if not existing:

            cursor.execute(
                """
                INSERT INTO user_settings
                (
                    user_id,
                    auto_save_outputs,
                    sequential_ai,
                    dark_mode
                )
                VALUES (%s, %s, %s, %s)
                """,
                (
                    session["user_id"],
                    value if setting == "auto_save_outputs" else True,
                    value if setting == "sequential_ai" else True,
                    value if setting == "dark_mode" else False
                )
            )

        # If settings already exist, update the selected setting

        else:

            if setting == "auto_save_outputs":

                cursor.execute(
                    """
                    UPDATE user_settings
                    SET auto_save_outputs = %s
                    WHERE user_id = %s
                    """,
                    (value, session["user_id"])
                )

            elif setting == "sequential_ai":

                cursor.execute(
                    """
                    UPDATE user_settings
                    SET sequential_ai = %s
                    WHERE user_id = %s
                    """,
                    (value, session["user_id"])
                )

            elif setting == "dark_mode":

                cursor.execute(
                    """
                    UPDATE user_settings
                    SET dark_mode = %s
                    WHERE user_id = %s
                    """,
                    (value, session["user_id"])
                )
            
            elif setting == "notifications":

               cursor.execute(
                 """
                 UPDATE user_settings
                 SET notifications = %s
                 WHERE user_id = %s
                 """,
                (value, session["user_id"])
            )

        connection.commit()

        cursor.close()
        connection.close()

        return {
            "success": True
        }

    except Exception as e:

        return {
            "success": False,
            "message": str(e)
        }, 500

@app.route("/logout")
def logout():

    session.clear()

    return redirect("/")

def format_pdf_line(line):
    line = line.strip()

    if not line:
        return ""

    # Markdown headings
    if line.startswith("### "):
        return line[4:]

    if line.startswith("## "):
        return line[3:]

    if line.startswith("# "):
        return line[2:]

    # Markdown horizontal line
    if line in ["---", "***", "___"]:
        return ""

    # Bold markdown
    line = line.replace("**", "")

    return line    


@app.route("/download-project/<int:project_id>/pdf")
def download_project_pdf(project_id):

    if "user_id" not in session:
        return redirect("/login")

    try:
        connection = mysql.connector.connect(**DB_CONFIG)
        print("CONNECTED DATABASE:", connection.database)

        cursor = connection.cursor(dictionary=True)

        # ---------------------------------------------------------
        # 1. Get project details
        # ---------------------------------------------------------
        cursor.execute("""
            SELECT id, project_title, project_goal
            FROM projects
            WHERE id = %s AND user_id = %s
        """, (project_id, session["user_id"]))

        project = cursor.fetchone()

        if not project:
            cursor.close()
            connection.close()
            return "Project not found!"

        # ---------------------------------------------------------
        # 2. Get only the latest output for each AI stage
        # ---------------------------------------------------------
        cursor.execute("""
            SELECT output_type, content
            FROM ai_outputs
            WHERE project_id = %s
            AND id IN (
                SELECT MAX(id)
                FROM ai_outputs
                WHERE project_id = %s
                GROUP BY output_type
            )
            ORDER BY id ASC
        """, (project_id, project_id))

        outputs = cursor.fetchall()

        print("PDF USER ID:", session["user_id"])
        print("PDF OUTPUT COUNT:", len(outputs))

        cursor.close()
        connection.close()

        # ---------------------------------------------------------
        # 3. Create PDF
        # ---------------------------------------------------------
        pdf_buffer = io.BytesIO()

        styles = getSampleStyleSheet()

        title_style = ParagraphStyle(
            "ProjectTitle",
            parent=styles["Title"],
            alignment=TA_CENTER,
            fontSize=20,
            leading=24,
            spaceAfter=12
        )

        subtitle_style = ParagraphStyle(
            "ProjectSubtitle",
            parent=styles["Heading2"],
            alignment=TA_CENTER,
            fontSize=13,
            leading=17,
            spaceAfter=25
        )

        section_style = ParagraphStyle(
            "SectionHeading",
            parent=styles["Heading1"],
            fontSize=15,
            leading=19,
            spaceBefore=16,
            spaceAfter=10
        )

        subsection_style = ParagraphStyle(
            "SubSectionHeading",
            parent=styles["Heading2"],
            fontSize=12,
            leading=16,
            spaceBefore=10,
            spaceAfter=7
        )

        body_style = ParagraphStyle(
            "ReportBody",
            parent=styles["BodyText"],
            fontSize=9.5,
            leading=14,
            spaceAfter=7
        )

        small_style = ParagraphStyle(
            "SmallText",
            parent=styles["BodyText"],
            fontSize=8.5,
            leading=12,
            textColor="#555555",
            spaceAfter=6
        )

        doc = SimpleDocTemplate(
            pdf_buffer,
            pagesize=A4,
            rightMargin=45,
            leftMargin=45,
            topMargin=45,
            bottomMargin=45
        )

        story = []

        # ---------------------------------------------------------
        # 4. Report Cover
        # ---------------------------------------------------------

        story.append(Spacer(1, 60))

        story.append(
            Paragraph(
                "PROJECTPILOT",
                title_style
            )
        )

        story.append(
            Paragraph(
                "AI-Based Autonomous Software Development Agent",
                subtitle_style
            )
        )

        story.append(
            Paragraph(
                "PROJECT REPORT",
                section_style
            )
        )

        story.append(
            Paragraph(
                project["project_title"],
                subsection_style
            )
        )

        story.append(Spacer(1, 20))

        story.append(
            Paragraph(
                "Generated using ProjectPilot AI Development Workflow",
                small_style
            )
        )

        story.append(PageBreak())

        # ---------------------------------------------------------
        # 5. Abstract
        # ---------------------------------------------------------

        story.append(
            Paragraph(
                "1. ABSTRACT",
                section_style
            )
        )

        abstract_text = (
            "ProjectPilot is an AI-Based Autonomous Software Development Agent "
            "designed to assist users in transforming a software project idea into "
            "a structured software development plan. The system analyzes the given "
            "project goal and sequentially generates requirements, tasks, system "
            "architecture, database design, code drafts, test cases, review and "
            "refinement suggestions, and project documentation."
        )

        story.append(
            Paragraph(
                abstract_text,
                body_style
            )
        )

        # ---------------------------------------------------------
        # 6. Introduction
        # ---------------------------------------------------------

        story.append(
            Paragraph(
                "2. INTRODUCTION",
                section_style
            )
        )

        introduction_text = (
            "Software development normally requires several stages such as "
            "requirement analysis, system design, database planning, coding, "
            "testing, review, and documentation. ProjectPilot uses Generative AI "
            "to support these stages through an autonomous sequential workflow. "
            "The system accepts a software project goal and generates useful "
            "development outputs for each stage."
        )

        story.append(
            Paragraph(
                introduction_text,
                body_style
            )
        )

        # ---------------------------------------------------------
        # 7. Problem Statement
        # ---------------------------------------------------------

        story.append(
            Paragraph(
                "3. PROBLEM STATEMENT",
                section_style
            )
        )

        problem_text = (
            "Developing a software project from an initial idea requires "
            "considerable planning and technical knowledge. Students and "
            "beginner developers may find it difficult to identify requirements, "
            "divide the project into tasks, design architecture and databases, "
            "prepare code drafts, create test cases, and maintain proper "
            "documentation. ProjectPilot addresses this problem by providing "
            "an AI-assisted development workflow."
        )

        story.append(
            Paragraph(
                problem_text,
                body_style
            )
        )

        # ---------------------------------------------------------
        # 8. Objectives
        # ---------------------------------------------------------

        story.append(
            Paragraph(
                "4. OBJECTIVES",
                section_style
            )
        )

        objectives = [
            "Analyze a software project goal using Generative AI.",
            "Generate functional and non-functional requirements.",
            "Decompose the project into manageable development tasks.",
            "Generate system architecture and database design.",
            "Generate initial code drafts based on project requirements.",
            "Generate software test cases.",
            "Review and refine generated development outputs.",
            "Generate structured project documentation."
        ]

        for index, objective in enumerate(objectives, start=1):
            story.append(
                Paragraph(
                    f"{index}. {objective}",
                    body_style
                )
            )

        # ---------------------------------------------------------
        # 9. Existing System
        # ---------------------------------------------------------

        story.append(
            Paragraph(
                "5. EXISTING SYSTEM",
                section_style
            )
        )

        existing_text = (
            "In a conventional software development process, developers "
            "manually perform requirement analysis, task planning, architecture "
            "design, database design, coding, testing, review, and documentation. "
            "The process may require significant time and repeated manual effort."
        )

        story.append(
            Paragraph(
                existing_text,
                body_style
            )
        )

        # ---------------------------------------------------------
        # 10. Proposed System
        # ---------------------------------------------------------

        story.append(
            Paragraph(
                "6. PROPOSED SYSTEM",
                section_style
            )
        )

        proposed_text = (
            "ProjectPilot proposes an AI-based sequential software development "
            "agent. The user provides a software project goal, after which the "
            "system processes the project through multiple development stages. "
            "Each stage produces an output that can be used by the following "
            "stage, creating a structured development workflow."
        )

        story.append(
            Paragraph(
                proposed_text,
                body_style
            )
        )

        # ---------------------------------------------------------
        # 11. Project Goal
        # ---------------------------------------------------------

        story.append(
            Paragraph(
                "7. PROJECT GOAL",
                section_style
            )
        )

        story.append(
            Paragraph(
                project["project_goal"],
                body_style
            )
        )

        # ---------------------------------------------------------
        # 12. AI Development Workflow
        # ---------------------------------------------------------

        story.append(
            Paragraph(
                "8. AI DEVELOPMENT WORKFLOW",
                section_style
            )
        )

        workflow = [
            "Project Idea Input",
            "AI Project Analysis",
            "Requirement Generation",
            "Task Decomposition",
            "Architecture Design",
            "Database Design",
            "Code Draft Generation",
            "Test Case Generation",
            "Review & Refinement",
            "Documentation"
        ]

        for index, stage in enumerate(workflow, start=1):
            story.append(
                Paragraph(
                    f"{index}. {stage}",
                    body_style
                )
            )

        # ---------------------------------------------------------
        # 13. AI Generated Outputs
        # ---------------------------------------------------------

        story.append(
            Paragraph(
                "9. AI GENERATED DEVELOPMENT OUTPUTS",
                section_style
            )
        )

        previous_stage = ""

        for output in outputs:

            output_type = output["output_type"]
            content = output["content"]

            # Avoid immediately repeated stage names
            if output_type == previous_stage:
                continue

            previous_stage = output_type

            story.append(
                Paragraph(
                    output_type,
                    subsection_style
                )
            )

            previous_line = ""

            for line in content.splitlines():

                clean_line = line.strip()

                if clean_line:

                    # Avoid immediately repeated identical lines
                    if clean_line == previous_line:
                        continue

                    previous_line = clean_line

                    safe_line = format_pdf_line(line
                        .replace("\u2011", "-")
                        .replace("\u2012", "-")
                        .replace("\u2013", "-")
                        .replace("\u2014", "-")
                        .replace("\u2212", "-")
                        .replace("\u00a0", " ")
                        .replace("&", "&amp;")
                        .replace("<", "&lt;")
                        .replace(">", "&gt;")
                    )

                    story.append(
                        Paragraph(
                            safe_line,
                            body_style
                        )
                    )

                else:

                    story.append(
                        Spacer(1, 5)
                    )

            story.append(
                Spacer(1, 10)
            )

        # ---------------------------------------------------------
        # 14. Results
        # ---------------------------------------------------------

        story.append(
            Paragraph(
                "10. RESULTS",
                section_style
            )
        )

        result_text = (
            "ProjectPilot successfully processes a software project goal through "
            "the defined AI development workflow. The system generates structured "
            "outputs for requirements, tasks, architecture, database design, "
            "code, testing, review, and documentation."
        )

        story.append(
            Paragraph(
                result_text,
                body_style
            )
        )

        # ---------------------------------------------------------
        # 15. Advantages
        # ---------------------------------------------------------

        story.append(
            Paragraph(
                "11. ADVANTAGES",
                section_style
            )
        )

        advantages = [
            "Reduces manual effort in initial software planning.",
            "Provides a structured development workflow.",
            "Helps beginners understand software development stages.",
            "Generates requirements and development tasks automatically.",
            "Supports architecture and database planning.",
            "Provides initial code and test case drafts.",
            "Supports review and refinement of generated outputs.",
            "Improves project documentation."
        ]

        for index, advantage in enumerate(advantages, start=1):
            story.append(
                Paragraph(
                    f"{index}. {advantage}",
                    body_style
                )
            )

        # ---------------------------------------------------------
        # 16. Limitations
        # ---------------------------------------------------------

        story.append(
            Paragraph(
                "12. LIMITATIONS",
                section_style
            )
        )

        limitations = [
            "Generated outputs may require human verification.",
            "AI-generated code may require modification before production use.",
            "Output quality depends on the clarity of the project goal.",
            "AI services may have usage and availability limitations."
        ]

        for index, limitation in enumerate(limitations, start=1):
            story.append(
                Paragraph(
                    f"{index}. {limitation}",
                    body_style
                )
            )

        # ---------------------------------------------------------
        # 17. Future Enhancements
        # ---------------------------------------------------------

        story.append(
            Paragraph(
                "13. FUTURE ENHANCEMENTS",
                section_style
            )
        )

        future_items = [
            "Support for multiple AI providers.",
            "Automatic project source-code generation.",
            "Automatic execution and validation of generated code.",
            "GitHub repository integration.",
            "Advanced code quality analysis.",
            "Automatic deployment assistance.",
            "Improved project documentation generation."
        ]

        for index, item in enumerate(future_items, start=1):
            story.append(
                Paragraph(
                    f"{index}. {item}",
                    body_style
                )
            )

        # ---------------------------------------------------------
        # 18. Conclusion
        # ---------------------------------------------------------

        story.append(
            Paragraph(
                "14. CONCLUSION",
                section_style
            )
        )

        conclusion_text = (
            "ProjectPilot demonstrates how Generative AI can be integrated into "
            "the software development process to assist users from project idea "
            "analysis through documentation. By combining multiple AI-driven "
            "development stages into a sequential workflow, the system provides "
            "a practical approach for structured and efficient software project "
            "development."
        )

        story.append(
            Paragraph(
                conclusion_text,
                body_style
            )
        )

        # ---------------------------------------------------------
        # 19. References
        # ---------------------------------------------------------

        story.append(
            Paragraph(
                "15. REFERENCES",
                section_style
            )
        )

        references = [
            "Python Flask Documentation",
            "MySQL Documentation",
            "Generative AI API Documentation",
            "Prompt Engineering Concepts",
            "Software Engineering and Software Development Life Cycle Concepts"
        ]

        for index, reference in enumerate(references, start=1):
            story.append(
                Paragraph(
                    f"{index}. {reference}",
                    body_style
                )
            )

        # ---------------------------------------------------------
        # 20. Build PDF
        # ---------------------------------------------------------

        doc.build(story)

        pdf_buffer.seek(0)

        return send_file(
            pdf_buffer,
            as_attachment=True,
            download_name=f"ProjectPilot_{project_id}.pdf",
            mimetype="application/pdf"
        )

    except Exception as e:
        return f"PDF Download Error: {e}"


@app.route("/download-project/<int:project_id>/docx")
def download_project_docx(project_id):

    if "user_id" not in session:
        return redirect("/login")

    try:
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor(dictionary=True)

        # Get project details
        cursor.execute("""
            SELECT id, project_title
            FROM projects
            WHERE id = %s AND user_id = %s
        """, (project_id, session["user_id"]))

        project = cursor.fetchone()

        if not project:
            cursor.close()
            connection.close()
            return "Project not found!"

        # Get all AI outputs without changing their content
        cursor.execute("""
            SELECT output_type, content
            FROM ai_outputs
            WHERE project_id = %s
            ORDER BY id ASC
        """, (project_id,))

        outputs = cursor.fetchall()

        cursor.close()
        connection.close()

        # -------------------------------------------------
        # CREATE WORD DOCUMENT
        # -------------------------------------------------

        document = Document()

        section = document.sections[0]
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.85)
        section.right_margin = Inches(0.85)

        # Default font
        normal_style = document.styles["Normal"]
        normal_style.font.name = "Arial"
        normal_style.font.size = Pt(10)
        normal_style.font.color.rgb = RGBColor(45, 55, 72)

        # -------------------------------------------------
        # HEADER
        # -------------------------------------------------

        header = section.header
        header_paragraph = header.paragraphs[0]
        header_paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT

        header_run = header_paragraph.add_run(
            "PROJECTPILOT  |  AI DEVELOPMENT REPORT"
        )
        header_run.font.name = "Arial"
        header_run.font.size = Pt(8)
        header_run.font.color.rgb = RGBColor(100, 116, 139)

        # -------------------------------------------------
        # FOOTER
        # -------------------------------------------------

        footer = section.footer
        footer_paragraph = footer.paragraphs[0]
        footer_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

        footer_run = footer_paragraph.add_run(
            "Generated using ProjectPilot AI Development Workflow"
        )
        footer_run.font.name = "Arial"
        footer_run.font.size = Pt(8)
        footer_run.font.color.rgb = RGBColor(100, 116, 139)

        # -------------------------------------------------
        # TITLE PAGE
        # -------------------------------------------------

        document.add_paragraph("\n\n\n")

        title = document.add_heading("PROJECTPILOT", 0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        for run in title.runs:
            run.font.name = "Arial"
            run.font.size = Pt(30)
            run.font.bold = True
            run.font.color.rgb = RGBColor(37, 99, 235)

        subtitle = document.add_paragraph()
        subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER

        subtitle_run = subtitle.add_run(
            "AI-Based Autonomous Software Development Agent"
        )
        subtitle_run.font.name = "Arial"
        subtitle_run.font.size = Pt(15)
        subtitle_run.font.color.rgb = RGBColor(71, 85, 105)

        document.add_paragraph("\n")

        report_title = document.add_paragraph()
        report_title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        report_run = report_title.add_run("PROJECT DEVELOPMENT REPORT")
        report_run.bold = True
        report_run.font.size = Pt(18)
        report_run.font.color.rgb = RGBColor(30, 64, 175)

        document.add_paragraph("\n")

        project_name = document.add_paragraph()
        project_name.alignment = WD_ALIGN_PARAGRAPH.CENTER

        project_run = project_name.add_run(project["project_title"])
        project_run.bold = True
        project_run.font.size = Pt(16)
        project_run.font.color.rgb = RGBColor(30, 41, 59)

        document.add_paragraph("\n\n")

        date_paragraph = document.add_paragraph()
        date_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

        date_run = date_paragraph.add_run(
            "Generated on: " + datetime.now().strftime("%d-%m-%Y")
        )
        date_run.font.size = Pt(10)
        date_run.font.color.rgb = RGBColor(100, 116, 139)

        document.add_page_break()

        # -------------------------------------------------
        # INLINE MARKDOWN FORMATTING
        # -------------------------------------------------

        def add_formatted_text(paragraph, text):

            pattern = r"(\*\*.*?\*\*|\*.*?\*|`.*?`)"

            parts = re.split(pattern, text)

            for part in parts:

                if not part:
                    continue

                if part.startswith("**") and part.endswith("**"):
                    run = paragraph.add_run(part[2:-2])
                    run.bold = True

                elif part.startswith("*") and part.endswith("*"):
                    run = paragraph.add_run(part[1:-1])
                    run.italic = True

                elif part.startswith("`") and part.endswith("`"):
                    run = paragraph.add_run(part[1:-1])
                    run.font.name = "Consolas"
                    run.font.size = Pt(9)
                    run.font.color.rgb = RGBColor(30, 64, 175)

                else:
                    run = paragraph.add_run(part)

                run.font.name = run.font.name or "Arial"

        # -------------------------------------------------
        # MARKDOWN TABLE CONVERSION
        # -------------------------------------------------

        def is_table_separator(line):

            cells = [
                cell.strip()
                for cell in line.strip().strip("|").split("|")
            ]

            return (
                len(cells) > 0
                and all(
                    re.fullmatch(r":?-{3,}:?", cell.replace(" ", ""))
                    for cell in cells
                )
            )

        def get_table_cells(line):

            return [
                cell.strip().replace("<br>", "\n").replace("<br/>", "\n")
                for cell in line.strip().strip("|").split("|")
            ]

        def add_markdown_table(lines):

            rows = []

            for line in lines:

                if is_table_separator(line):
                    continue

                rows.append(get_table_cells(line))

            if not rows:
                return

            column_count = max(len(row) for row in rows)

            table = document.add_table(
                rows=0,
                cols=column_count
            )

            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            table.style = "Table Grid"

            for row_index, row_data in enumerate(rows):

                cells = table.add_row().cells

                for column_index in range(column_count):

                    value = (
                        row_data[column_index]
                        if column_index < len(row_data)
                        else ""
                    )

                    cell = cells[column_index]
                    cell.vertical_alignment = (
                        WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    )

                    paragraph = cell.paragraphs[0]
                    paragraph.paragraph_format.space_after = Pt(3)
                    paragraph.paragraph_format.space_before = Pt(3)

                    add_formatted_text(paragraph, value)

                    for run in paragraph.runs:
                        run.font.size = Pt(8)

                    # Format first row as table header
                    if row_index == 0:

                        shading = OxmlElement("w:shd")
                        shading.set(qn("w:fill"), "1E40AF")
                        cell._tc.get_or_add_tcPr().append(shading)

                        for run in paragraph.runs:
                            run.bold = True
                            run.font.color.rgb = RGBColor(255, 255, 255)

        # -------------------------------------------------
        # CONTENT FORMATTER
        # -------------------------------------------------

        def add_output_content(content):

            lines = content.splitlines()

            index = 0
            inside_code = False

            while index < len(lines):

                line = lines[index]
                clean_line = line.strip()

                # Empty lines
                if not clean_line:
                    index += 1
                    continue

                # Code block start and end
                if clean_line.startswith("```"):

                    inside_code = not inside_code
                    index += 1
                    continue

                # Code block content
                if inside_code:

                    paragraph = document.add_paragraph()
                    paragraph.paragraph_format.left_indent = Inches(0.25)
                    paragraph.paragraph_format.space_after = Pt(2)

                    run = paragraph.add_run(line)
                    run.font.name = "Consolas"
                    run.font.size = Pt(8)
                    run.font.color.rgb = RGBColor(30, 41, 59)

                    index += 1
                    continue

                # Markdown table
                if "|" in clean_line and clean_line.startswith("|"):

                    table_lines = []

                    while index < len(lines):

                        current_line = lines[index].strip()

                        if "|" in current_line and current_line.startswith("|"):
                            table_lines.append(current_line)
                            index += 1
                        else:
                            break

                    add_markdown_table(table_lines)
                    document.add_paragraph()
                    continue

                # Horizontal separator
                if re.fullmatch(r"[-*_]{3,}", clean_line):
                    index += 1
                    continue

                # Markdown headings
                if clean_line.startswith("#"):

                    heading_text = clean_line.lstrip("#").strip()
                    heading_level = min(
                        len(clean_line) - len(clean_line.lstrip("#")),
                        3
                    )

                    document.add_heading(
                        heading_text,
                        level=max(1, heading_level)
                    )

                    index += 1
                    continue

                # Numbered section headings written in capital letters
                if (
                    len(clean_line) < 100
                    and clean_line.upper() == clean_line
                    and re.search(r"[A-Z]", clean_line)
                    and not clean_line.startswith(("-", "*"))
                ):

                    document.add_heading(clean_line, level=2)
                    index += 1
                    continue

                # Bullet list
                if re.match(r"^[-*+]\s+", clean_line):

                    list_text = re.sub(
                        r"^[-*+]\s+",
                        "",
                        clean_line
                    )

                    paragraph = document.add_paragraph(
                        style="List Bullet"
                    )
                    add_formatted_text(paragraph, list_text)

                    index += 1
                    continue

                # Numbered list
                if re.match(r"^\d+[\.)]\s+", clean_line):

                    list_text = re.sub(
                        r"^\d+[\.)]\s+",
                        "",
                        clean_line
                    )

                    paragraph = document.add_paragraph(
                        style="List Number"
                    )
                    add_formatted_text(paragraph, list_text)

                    index += 1
                    continue

                # Normal paragraph
                paragraph = document.add_paragraph()
                paragraph.paragraph_format.space_after = Pt(6)
                paragraph.paragraph_format.line_spacing = 1.15

                add_formatted_text(paragraph, clean_line)

                index += 1

        # -------------------------------------------------
        # ADD ALL AI OUTPUTS
        # -------------------------------------------------

        for output in outputs:

            document.add_heading(
                str(output["output_type"]).replace("_", " ").title(),
                level=1
            )

            add_output_content(output["content"] or "")

            document.add_paragraph()

        # -------------------------------------------------
        # SAVE DOCX FILE
        # -------------------------------------------------

        docx_buffer = io.BytesIO()

        document.save(docx_buffer)
        docx_buffer.seek(0)

        return send_file(
            docx_buffer,
            as_attachment=True,
            download_name=f"ProjectPilot_{project_id}.docx",
            mimetype=(
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document"
            )
        )

    except Exception as e:
        return f"DOCX Download Error: {e}"
# =========================================================
# RUN APPLICATION
# =========================================================

if __name__ == "__main__":

    print("ProjectPilot is running")

    app.run(
        debug=True
    )