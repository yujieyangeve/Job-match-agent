JOBS = [
    {
        "id": 1,
        "title": "Backend Engineer",
        "description": "Design and implement high-concurrency backend services using Python, Flask/Django, REST APIs, databases, and caching optimization.",
        "skills": ["Python", "Flask", "Django", "REST API", "MySQL", "Redis", "High Concurrency"]
    },
    {
        "id": 2,
        "title": "Frontend Engineer",
        "description": "Build interactive web frontends with React/Vue, browser compatibility, performance optimization, and component-driven development.",
        "skills": ["JavaScript", "HTML", "CSS", "React", "Vue", "Performance Optimization", "Component Development"]
    },
    {
        "id": 3,
        "title": "Data Engineer",
        "description": "Build data pipelines and platforms with ETL, data warehousing, PySpark, SQL, and data modeling skills.",
        "skills": ["Python", "SQL", "ETL", "Data Warehouse", "Spark", "Airflow", "Data Modeling"]
    },
    {
        "id": 4,
        "title": "DevOps Engineer",
        "description": "Manage cloud deployment and automation with Docker, Kubernetes, CI/CD, monitoring, and infrastructure as code.",
        "skills": ["Docker", "Kubernetes", "CI/CD", "Terraform", "Prometheus", "Infrastructure Automation"]
    },
    {
        "id": 5,
        "title": "Fullstack Engineer",
        "description": "Develop end-to-end applications across frontend and backend layers, designing system architecture and delivering full-stack solutions.",
        "skills": ["Python", "JavaScript", "React", "Flask", "API Design", "Databases"]
    }
]


def get_job_text(job):
    skills = ", ".join(job.get("skills", []))
    return f"{job['title']}. {job['description']} Skills: {skills}."
