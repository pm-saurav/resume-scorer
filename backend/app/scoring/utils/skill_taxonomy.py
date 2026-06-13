"""
Skill taxonomy — hardcoded alias mappings for common tech skills.
Used by keyword_match to catch obvious synonyms before falling back to the LLM.
"""

# Maps alias → canonical name
SKILL_ALIASES: dict[str, str] = {
    # Programming languages
    "js": "javascript",
    "ts": "typescript",
    "py": "python",
    "golang": "go",
    "c++": "cpp",
    "c#": "csharp",
    "node": "nodejs",
    "node.js": "nodejs",
    "react.js": "react",
    "reactjs": "react",
    "vue.js": "vue",
    "vuejs": "vue",
    "angular.js": "angular",
    "angularjs": "angular",
    "next.js": "nextjs",
    "nextjs": "nextjs",
    "express.js": "express",
    "expressjs": "express",

    # Cloud & infra
    "aws": "amazon web services",
    "gcp": "google cloud platform",
    "google cloud": "google cloud platform",
    "azure": "microsoft azure",
    "k8s": "kubernetes",
    "docker compose": "docker",
    "ec2": "amazon ec2",
    "s3": "amazon s3",
    "lambda": "aws lambda",
    "rds": "amazon rds",
    "cloudfront": "amazon cloudfront",

    # Databases
    "postgres": "postgresql",
    "pg": "postgresql",
    "mongo": "mongodb",
    "mysql": "mysql",
    "mssql": "microsoft sql server",
    "sql server": "microsoft sql server",
    "dynamo": "dynamodb",
    "dynamodb": "dynamodb",
    "redis": "redis",
    "elasticsearch": "elasticsearch",
    "es": "elasticsearch",

    # ML/AI
    "pytorch": "pytorch",
    "torch": "pytorch",
    "tf": "tensorflow",
    "tensor flow": "tensorflow",
    "sklearn": "scikit-learn",
    "scikit learn": "scikit-learn",
    "ml": "machine learning",
    "dl": "deep learning",
    "nlp": "natural language processing",
    "cv": "computer vision",
    "llm": "large language models",
    "genai": "generative ai",
    "gen ai": "generative ai",

    # Tools & frameworks
    "ci/cd": "ci cd",
    "cicd": "ci cd",
    "github actions": "github actions",
    "gh actions": "github actions",
    "jenkins": "jenkins",
    "terraform": "terraform",
    "tf": "terraform",
    "ansible": "ansible",
    "grafana": "grafana",
    "prometheus": "prometheus",
    "datadog": "datadog",
    "splunk": "splunk",
    "kafka": "apache kafka",
    "rabbitmq": "rabbitmq",
    "airflow": "apache airflow",
    "spark": "apache spark",

    # Methodologies
    "agile": "agile",
    "scrum": "scrum",
    "kanban": "kanban",
    "tdd": "test driven development",
    "bdd": "behavior driven development",
    "oop": "object oriented programming",

    # Data
    "etl": "extract transform load",
    "bi": "business intelligence",
    "power bi": "microsoft power bi",
    "tableau": "tableau",
    "looker": "looker",
    "dbt": "dbt",
    "snowflake": "snowflake",
    "bigquery": "google bigquery",
    "bq": "google bigquery",
    "redshift": "amazon redshift",
}


def normalize_skill(skill: str) -> str:
    """Normalize a skill name using the taxonomy."""
    lower = skill.strip().lower()
    return SKILL_ALIASES.get(lower, lower)


def normalize_skills(skills: list[str]) -> list[str]:
    """Normalize a list of skill names."""
    seen = set()
    result = []
    for s in skills:
        norm = normalize_skill(s)
        if norm not in seen:
            seen.add(norm)
            result.append(norm)
    return result
