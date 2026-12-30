"""Conservative title hints. They never become profile evidence or eligibility rules."""

from typing import Literal

from sqlalchemy import or_

from app.jobs.models import Job

Area = Literal["software", "cloud_devops", "infrastructure", "networks", "security", "support", "data", "other"]
Level = Literal["entry", "mid", "senior", "lead"]

AREAS = {
    "software": "software|developer|desarrollador(a)?|programador(a)?|front[ -]?end|back[ -]?end|full[ -]?stack|qa|sdet|ios|android",
    "cloud_devops": "cloud|devops|devsecops|sre|site reliability|platform engineer|nube|kubernetes|aws|azure",
    "infrastructure": "infrastructure|infraestructura|sysadmin|systems? administrator|administrador de sistemas|linux|windows server",
    "networks": "network(s|ing)?|redes|telecomunicaciones|telecommunications",
    "security": "cyber|cybersecurity|security|ciberseguridad|seguridad informática|infosec|soc|appsec",
    "support": "technical support|customer support|it support|support engineer|soporte|help[ -]?desk|service desk|desktop support",
    "data": "data|datos|analytics|machine learning|ai|ml|business intelligence|database",
    "other": "sales|ventas|recruiter|accountant|contabilidad|marketing|legal|finance|finanzas|payroll",
}
LEVELS = {
    "entry": "junior|jr|intern(ship)?|entry[ -]level|trainee|pasante|practicante|graduate",
    "mid": "mid([ -]level)?|intermediate|intermedio|semi[ -]?senior|ssr",
    "senior": "senior|sr|sénior",
    "lead": "lead|principal|staff|líder|manager|director|head of|gerente",
}


def title_match(patterns: dict[str, str], value: str, include_unknown: bool):
    def matches(pattern: str):
        return Job.title.regexp_match(r"\m(" + pattern + r")\M", flags="i")

    match = matches(patterns[value])
    if include_unknown:
        return or_(match, ~matches("|".join(patterns.values())))
    return match
