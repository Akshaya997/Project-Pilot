from google import genai
import os
import time
from dotenv import load_dotenv
from groq import Groq

# Load environment variables from .env
load_dotenv()


# Gemini client
client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)
groq_client = Groq(
    api_key=os.getenv("GROQ_API_KEY")
)


def generate_ai_response(prompt):

    # ---------------------------------------------------------
    # 1. Try Gemini first
    # ---------------------------------------------------------

    for attempt in range(3):

        try:
            print("Trying Gemini...")
            response = client.models.generate_content(
                model="gemini-3.6-flash",
                contents=prompt
            )

            if response.text:
                return response.text

        except Exception as e:

            error_message = str(e)

            # Gemini temporary server issue
            if "503" in error_message and attempt < 2:
                time.sleep(10)
                continue

            # Gemini quota / rate limit
            if "429" in error_message:
                break

            # Any other Gemini error
            break


    # ---------------------------------------------------------
    # 2. Gemini unavailable → Try Groq
    # ---------------------------------------------------------

    try:

        response = groq_client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.7
        )

        if response.choices:

            return response.choices[0].message.content

    except Exception as e:

        print("Groq AI Error:", e)


    # ---------------------------------------------------------
    # 3. Both AI services unavailable
    # ---------------------------------------------------------

    return (
        "AI generation is temporarily unavailable. "
        "Please try again later."
    )


# ---------------------------------------------------------
# 01. Project Analysis
# ---------------------------------------------------------

def analyze_project(project_title, project_goal):

    prompt = f"""
You are an AI software development assistant.

Analyze the following software project:

Project Title:
{project_title}

Project Goal:
{project_goal}

Provide a simple software development analysis with:

1. Project Overview
2. Main Objectives
3. Functional Requirements
4. Non-Functional Requirements
5. Main Modules
6. Suggested Technologies
7. Development Tasks

Give the answer in a clear and organized format.
"""

    return generate_ai_response(prompt)


# ---------------------------------------------------------
# 02. Requirement Generation
# ---------------------------------------------------------

def generate_requirements(project_title, project_goal):

    prompt = f"""
You are an AI software development assistant.

Generate software requirements for the following project:

Project Title:
{project_title}

Project Goal:
{project_goal}

Provide:

1. Functional Requirements
2. Non-Functional Requirements

Keep the requirements clear, practical, and suitable for a software project.
"""

    return generate_ai_response(prompt)


# ---------------------------------------------------------
# 03. Task Decomposition
# ---------------------------------------------------------

def generate_tasks(project_title, project_goal):

    prompt = f"""
You are an AI software development assistant.

Break the following software project into clear development tasks.

Project Title:
{project_title}

Project Goal:
{project_goal}

Generate a practical task list in development order.

For each task, provide:

1. Task Name
2. Task Description
3. Priority

Keep the tasks simple, clear, and suitable for a student software project.
"""

    return generate_ai_response(prompt)


# ---------------------------------------------------------
# 04. Architecture Design
# ---------------------------------------------------------

def generate_architecture(project_title, project_goal):

    prompt = f"""
You are an AI software development architect.

Design a suitable software architecture for the following project:

Project Title:
{project_title}

Project Goal:
{project_goal}

Provide:

1. Architecture Overview
2. Frontend Components
3. Backend Components
4. Database Components
5. Communication Flow
6. Suggested Technology Stack

Keep the architecture practical, simple, and suitable for a student software project.
"""

    return generate_ai_response(prompt)


# ---------------------------------------------------------
# 05. Database Design
# ---------------------------------------------------------

def generate_database_design(project_title, project_goal):

    prompt = f"""
You are an AI software database designer.

Design a suitable database structure for the following software project:

Project Title:
{project_title}

Project Goal:
{project_goal}

Provide:

1. Database Overview
2. Main Entities / Tables
3. Table Names
4. Important Fields / Columns for each table
5. Primary Keys
6. Foreign Keys
7. Relationships between tables
8. Suggested Database Technology

Keep the database design practical, simple, and suitable for a student software project.
"""

    return generate_ai_response(prompt)


# ---------------------------------------------------------
# 06. Code Draft Generation
# ---------------------------------------------------------

def generate_code_draft(project_title, project_goal):

    prompt = f"""
You are an AI software development assistant.

Generate a basic code draft for the following software project:

Project Title:
{project_title}

Project Goal:
{project_goal}

Provide:

1. Suggested Project Structure
2. Main Files and Their Purpose
3. Frontend Code Draft
4. Backend Code Draft
5. Database Connection Code Draft
6. Important Implementation Notes

Generate simple, practical code suitable for a student software project.
Do not assume a specific project domain unless it is mentioned in the project goal.
"""

    return generate_ai_response(prompt)


# ---------------------------------------------------------
# 07. Test Case Generation
# ---------------------------------------------------------

def generate_test_cases(project_title, project_goal):

    prompt = f"""
You are an AI software testing assistant.

Generate test cases for the following software project:

Project Title:
{project_title}

Project Goal:
{project_goal}

For each test case provide:

1. Test Case ID
2. Test Case Description
3. Input
4. Expected Result
5. Test Status

Generate practical test cases covering the important features of the project.
Keep them clear and suitable for a student software project.
"""

    return generate_ai_response(prompt)


# ---------------------------------------------------------
# 08. Review & Refinement
# ---------------------------------------------------------

def review_and_refine(project_title, project_goal):

    prompt = f"""
You are an AI software development reviewer.

Review the following software project:

Project Title:
{project_title}

Project Goal:
{project_goal}

Provide:

1. Overall Review
2. Possible Issues
3. Missing Requirements
4. Improvement Suggestions
5. Recommended Changes
6. Final Quality Assessment

Keep the review practical, clear, and suitable for a student software project.
"""

    return generate_ai_response(prompt)


# ---------------------------------------------------------
# 09. Documentation
# ---------------------------------------------------------

def generate_documentation(project_title, project_goal):

    prompt = f"""
You are an AI software documentation assistant.

Create a complete software project documentation for:

Project Title:
{project_title}

Project Goal:
{project_goal}

Prepare the documentation with the following sections:

1. Project Overview
2. Problem Statement
3. Objectives
4. Functional Requirements
5. Non-Functional Requirements
6. Main Modules
7. System Architecture
8. Database Design
9. Development Tasks
10. Testing Approach
11. Review and Improvements
12. Conclusion

Keep the documentation clear, well-organized, practical,
and suitable for an MCA student software project.
"""

    return generate_ai_response(prompt)