"""Seed demo personas for instant Milestone 1 exploration (no real PHI)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import ConsentRecord, Observation, Profile, User
from app.scoring.engine import normalize_value
from app.security import hash_password

PERSONAS = [
    {
        "key": "arjun",
        "email": "demo-optimal@youthcraft.local",
        "display_name": "Arjun Mehta (Demo)",
        "sex": "male",
        "dob": date(1993, 6, 15),
        "observations": [
            ("hba1c", "5.4", "%", 18, "Dr. Lal PathLabs (Seed)"),
            ("glucose_fasting", "88", "mg/dL", 18, "Dr. Lal PathLabs (Seed)"),
            ("ldl_c", "138", "mg/dL", 18, "Dr. Lal PathLabs (Seed)"),
            ("hdl_c", "47", "mg/dL", 18, "Dr. Lal PathLabs (Seed)"),
            ("triglycerides", "96", "mg/dL", 18, "Dr. Lal PathLabs (Seed)"),
            ("cholesterol_total", "204", "mg/dL", 18, "Dr. Lal PathLabs (Seed)"),
            ("vitamin_d", "22", "ng/mL", 18, "Dr. Lal PathLabs (Seed)"),
            ("vitamin_b12", "420", "pg/mL", 18, "Dr. Lal PathLabs (Seed)"),
            ("hemoglobin", "15.4", "g/dL", 18, "Dr. Lal PathLabs (Seed)"),
            ("creatinine", "0.84", "mg/dL", 18, "Dr. Lal PathLabs (Seed)"),
            ("tsh", "1.9", "u[IU]/mL", 18, "Dr. Lal PathLabs (Seed)"),
            ("alt", "24", "U/L", 18, "Dr. Lal PathLabs (Seed)"),
        ],
    },
    {
        "key": "ananya",
        "email": "demo-critical@youthcraft.local",
        "display_name": "Ananya Rao (Demo)",
        "sex": "female",
        "dob": date(1991, 11, 4),
        "observations": [
            ("hba1c", "5.8", "%", 10, "Thyrocare (Seed)"),
            ("glucose_fasting", "104", "mg/dL", 10, "Thyrocare (Seed)"),
            ("ldl_c", "112", "mg/dL", 10, "Thyrocare (Seed)"),
            ("hdl_c", "58", "mg/dL", 10, "Thyrocare (Seed)"),
            ("vitamin_d", "16.5", "ng/mL", 10, "Thyrocare (Seed)"),
            ("hemoglobin", "5.8", "g/dL", 10, "Thyrocare (Seed)"),  # critical low banner demo
            ("tsh", "3.1", "u[IU]/mL", 10, "Thyrocare (Seed)"),
            ("potassium", "6.7", "mmol/L", 10, "Thyrocare (Seed)"),  # critical high banner demo
        ],
    },
]


def ensure_seed_personas(db: Session) -> None:
    s = get_settings()
    now = datetime.now(UTC)
    for p in PERSONAS:
        existing = db.scalar(select(User).where(User.email == p["email"]))
        if existing:
            continue
        user = User(
            email=p["email"],
            password_hash=hash_password("youthcraft-demo-123"),
            display_name=p["display_name"],
            role="member",
            is_seed_persona=True,
        )
        db.add(user)
        db.flush()
        db.add(
            Profile(
                user_id=user.id,
                date_of_birth=p["dob"],
                sex=p["sex"],
                timezone="Asia/Kolkata",
            )
        )
        db.add(
            ConsentRecord(
                user_id=user.id,
                consent_type="health_data_processing",
                version=s.consent_version,
                granted=True,
            )
        )
        for metric_id, val, unit, days_ago, src_name in p["observations"]:
            eff = now - timedelta(days=days_ago)
            norm_v, norm_u, _ = normalize_value(metric_id, unit, val)
            db.add(
                Observation(
                    user_id=user.id,
                    metric_id=metric_id,
                    source_type="seed",
                    source_name=src_name,
                    value=val,
                    unit_source=unit,
                    value_normalized=norm_v,
                    unit_normalized=norm_u,
                    effective_start_datetime=eff.isoformat(),
                    effective_epoch=int(eff.timestamp()),
                    timezone="Asia/Kolkata",
                    status="final",
                    quality_flags=[],
                    review_status="approved",
                    raw_payload_reference=f"seed:{p['key']}",
                )
            )
    db.commit()
