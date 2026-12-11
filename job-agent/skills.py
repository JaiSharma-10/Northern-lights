"""Skill taxonomy: how to spot each technology in job text, and where to learn it."""
import re

# (name, category, regex, learning resource title, url)
SKILLS = [
    # Warehouses / platforms
    ("Snowflake", "Data platform", r"\bsnowflake\b", "Snowflake University (SnowPro Core prep)", "https://learn.snowflake.com"),
    ("Databricks", "Data platform", r"\bdatabricks\b", "Databricks Academy", "https://www.databricks.com/learn/training"),
    ("BigQuery", "Data platform", r"\bbig ?query\b", "Google Cloud Skills Boost", "https://www.cloudskillsboost.google"),
    ("Redshift", "Data platform", r"\bredshift\b", "AWS Skill Builder", "https://skillbuilder.aws"),
    ("Synapse", "Data platform", r"\bsynapse\b", "Microsoft Learn", "https://learn.microsoft.com/training"),
    ("SAP HANA", "Data platform", r"\bsap hana\b|\bhana\b", "SAP Learning", "https://learning.sap.com"),
    ("Teradata", "Data platform", r"\bteradata\b", "Teradata docs", "https://docs.teradata.com"),
    # Snowflake features
    ("Snowpipe", "Snowflake feature", r"\bsnowpipe\b", "Snowflake docs: Snowpipe", "https://docs.snowflake.com"),
    ("Streams/Tasks", "Snowflake feature", r"\bstreams? (?:and|&) tasks?\b|\bsnowflake streams?\b", "Snowflake docs: Streams and Tasks", "https://docs.snowflake.com"),
    ("RBAC", "Governance", r"\brbac\b|role[- ]based access", "Snowflake docs: access control", "https://docs.snowflake.com"),
    # Transformation / processing
    ("dbt", "Transformation", r"\bdbt\b", "dbt Learn (dbt certification prep)", "https://learn.getdbt.com"),
    ("Spark", "Processing", r"\b(?:py)?spark\b", "Apache Spark docs", "https://spark.apache.org/docs/latest/"),
    ("Flink", "Processing", r"\bflink\b", "Apache Flink docs", "https://flink.apache.org"),
    ("Kafka", "Streaming", r"\bkafka\b", "Confluent Developer courses", "https://developer.confluent.io/courses"),
    ("Kinesis", "Streaming", r"\bkinesis\b", "AWS Skill Builder", "https://skillbuilder.aws"),
    # Orchestration
    ("Airflow", "Orchestration", r"\bairflow\b|\bmwaa\b", "Astronomer Academy (Airflow certification)", "https://academy.astronomer.io"),
    ("Control-M", "Orchestration", r"\bcontrol[- ]?m\b", "BMC Control-M docs", "https://docs.bmc.com"),
    ("Azure Data Factory", "Orchestration", r"azure data factory|\badf\b", "Microsoft Learn", "https://learn.microsoft.com/training"),
    # Cloud
    ("AWS", "Cloud", r"\baws\b|amazon web services", "AWS Skill Builder", "https://skillbuilder.aws"),
    ("S3", "Cloud", r"\bs3\b", "AWS Skill Builder", "https://skillbuilder.aws"),
    ("AWS Glue", "Cloud", r"\bglue\b", "AWS Skill Builder", "https://skillbuilder.aws"),
    ("AWS Lambda", "Cloud", r"\blambda\b", "AWS Skill Builder", "https://skillbuilder.aws"),
    ("Athena", "Cloud", r"\bathena\b", "AWS Skill Builder", "https://skillbuilder.aws"),
    ("Azure", "Cloud", r"\bazure\b", "Microsoft Learn", "https://learn.microsoft.com/training"),
    ("GCP", "Cloud", r"\bgcp\b|google cloud", "Google Cloud Skills Boost", "https://www.cloudskillsboost.google"),
    # Languages
    ("Python", "Language", r"\bpython\b", "Python tutorial", "https://docs.python.org/3/tutorial/"),
    ("SQL", "Language", r"(?<!no)\bsql\b", "Snowflake docs: SQL reference", "https://docs.snowflake.com"),
    ("Pandas", "Language", r"\bpandas\b", "pandas user guide", "https://pandas.pydata.org/docs/user_guide/"),
    ("Scala", "Language", r"\bscala\b", "Scala docs", "https://docs.scala-lang.org"),
    ("Java", "Language", r"\bjava\b(?!script)", "dev.java", "https://dev.java/learn/"),
    # Table formats
    ("Iceberg", "Table format", r"\biceberg\b", "Apache Iceberg docs", "https://iceberg.apache.org/docs/latest/"),
    ("Delta Lake", "Table format", r"\bdelta lake\b|\bdelta tables?\b", "Delta Lake docs", "https://docs.delta.io"),
    # Integration tools
    ("Fivetran/HVR", "Integration", r"\bfivetran\b|\bhvr\b", "Fivetran docs", "https://fivetran.com/docs"),
    ("SnapLogic", "Integration", r"\bsnaplogic\b", "SnapLogic docs", "https://docs.snaplogic.com"),
    ("Informatica", "Integration", r"\binformatica\b|\biics\b", "Informatica docs", "https://docs.informatica.com"),
    ("SSIS", "Integration", r"\bssis\b", "Microsoft Learn", "https://learn.microsoft.com/training"),
    ("ETL/ELT", "Integration", r"\betl\b|\belt\b", "dbt Learn", "https://learn.getdbt.com"),
    # DevOps
    ("Git", "DevOps", r"\bgit(?:hub|lab)?\b", "Pro Git book", "https://git-scm.com/book"),
    ("CI/CD", "DevOps", r"\bci\s*/\s*cd\b|\bjenkins\b|github actions|azure devops", "GitHub Actions docs", "https://docs.github.com/actions"),
    ("Terraform", "DevOps", r"\bterraform\b", "HashiCorp tutorials", "https://developer.hashicorp.com/terraform/tutorials"),
    ("Docker", "DevOps", r"\bdocker\b", "Docker get started", "https://docs.docker.com/get-started/"),
    ("Kubernetes", "DevOps", r"\bkubernetes\b|\bk8s\b", "Kubernetes tutorials", "https://kubernetes.io/docs/tutorials/"),
    # Modeling, quality, governance
    ("Data Modeling", "Modeling", r"data model(?:l)?ing|dimensional model|star schema|kimball|data vault", "Kimball Group techniques", "https://www.kimballgroup.com"),
    ("Medallion Architecture", "Modeling", r"\bmedallion\b", "Databricks Academy", "https://www.databricks.com/learn/training"),
    ("Data Quality", "Quality", r"data quality|great expectations|data validation", "Great Expectations docs", "https://docs.greatexpectations.io"),
    ("Data Governance", "Governance", r"data governance|data catalog|unity catalog|collibra|alation|purview", "Microsoft Learn: Purview", "https://learn.microsoft.com/training"),
    # BI
    ("Power BI", "BI", r"\bpower ?bi\b", "Microsoft Learn", "https://learn.microsoft.com/training"),
    ("Tableau", "BI", r"\btableau\b", "Tableau training", "https://www.tableau.com/learn/training"),
    ("Looker", "BI", r"\blooker\b", "Google Cloud Skills Boost", "https://www.cloudskillsboost.google"),
    # AI
    ("GenAI/LLM", "AI", r"\bllms?\b|\bgen ?ai\b|generative ai|vector (?:db|database|search)", "Anthropic courses", "https://github.com/anthropics/courses"),
]

_COMPILED = [(name, cat, re.compile(rx, re.I)) for name, cat, rx, _, _ in SKILLS]
CATEGORY = {name: cat for name, cat, *_ in SKILLS}
RESOURCE = {name: (title, url) for name, _, _, title, url in SKILLS}


def extract_skills(text: str) -> list[str]:
    """Return the canonical skill names mentioned in a piece of job text."""
    return [name for name, _, rx in _COMPILED if rx.search(text or "")]
