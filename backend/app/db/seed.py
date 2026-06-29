from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.investment import Investment
from app.models.lead import Lead
from app.models.listing import Listing
from app.models.pipeline import PipelineItem
from app.models.task import Task
from app.core.config import settings
from app.core.auth import get_password_hash
from app.db.models import User
from app.services.billing import PLAN_POWER_AGENT, PLAN_TEAM_BROKER, initialize_team_billing
from app.services.team_control import ensure_team_control_seed, list_team_agents

LISTING_SEED = [
    {
        "address": "1284 Crestline Drive",
        "price": 1450000,
        "property_type": "Modern hillside home",
        "bedrooms": 4,
        "bathrooms": 3.5,
        "square_feet": 2840,
        "city": "Los Angeles",
        "neighborhood": "Silver Lake",
        "status": "available",
        "image_url": "https://images.unsplash.com/photo-1505693416388-ac5ce068fe85?auto=format&fit=crop&w=1200&q=80",
        "monthly_views": 184,
        "lead_count": 23,
        "estimated_revenue": 45200,
        "description": "View-driven residence with warm modern interiors, pool terrace, and strong buyer engagement.",
        "notes": "Highlight sunset terrace and new staging package in next broker open.",
        "lot_size_sqft": 5100,
        "features": ["Pool", "View deck", "Chef kitchen"],
        "upgrades": ["Wide plank oak floors", "Smart lighting", "New HVAC"],
        "neighborhood_highlights": ["Sunset Junction", "Reservoir paths", "Design-forward retail"],
        "gallery_images": [
            "https://images.unsplash.com/photo-1505693416388-ac5ce068fe85?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1560185007-c5ca9d2c014d?auto=format&fit=crop&w=1200&q=80",
        ],
        "hoa_information": "No HOA",
        "tone": "luxury, sophisticated, warm",
        "mls_description": "Modern hillside home with strong indoor-outdoor flow and a premium Silver Lake presentation.",
        "social_version": "Silver Lake hillside modern with pool terrace and skyline views.",
        "luxury_version": "Elevated hillside living in Silver Lake with crisp architecture and curated finishes.",
    },
    {
        "address": "902 Harbor Pointe Avenue",
        "price": 980000,
        "property_type": "Townhome",
        "bedrooms": 3,
        "bathrooms": 2.5,
        "square_feet": 1960,
        "city": "Long Beach",
        "neighborhood": "Belmont Shore",
        "status": "pending",
        "image_url": "https://images.unsplash.com/photo-1494526585095-c41746248156?auto=format&fit=crop&w=1200&q=80",
        "monthly_views": 132,
        "lead_count": 17,
        "estimated_revenue": 31100,
        "description": "Coastal townhome with rooftop entertaining space and steady qualified buyer activity.",
        "notes": "Pending contingency removal this week. Keep backup buyers warm.",
        "lot_size_sqft": 1700,
        "features": ["Rooftop deck", "Attached garage", "Open kitchen"],
        "upgrades": ["Quartz counters", "Updated windows"],
        "neighborhood_highlights": ["2nd Street retail", "Beach access", "Dining corridor"],
        "gallery_images": [
            "https://images.unsplash.com/photo-1494526585095-c41746248156?auto=format&fit=crop&w=1200&q=80",
        ],
        "hoa_information": "$285/month HOA",
        "tone": "modern, confident, warm",
        "mls_description": "Belmont Shore townhome with rooftop deck and flexible entertaining spaces.",
        "social_version": "Pending in Belmont Shore after strong early traffic.",
        "luxury_version": None,
    },
    {
        "address": "74 Mesa Verde Court",
        "price": 2210000,
        "property_type": "Estate home",
        "bedrooms": 5,
        "bathrooms": 4.5,
        "square_feet": 4120,
        "city": "Irvine",
        "neighborhood": "Shady Canyon",
        "status": "sold",
        "image_url": "https://images.unsplash.com/photo-1512917774080-9991f1c4c750?auto=format&fit=crop&w=1200&q=80",
        "monthly_views": 226,
        "lead_count": 31,
        "estimated_revenue": 68800,
        "description": "Luxury estate campaign closed with premium positioning and strong referral interest.",
        "notes": "Archive closing package and request testimonial.",
        "lot_size_sqft": 11800,
        "features": ["Courtyard entry", "Resort yard", "Office suite"],
        "upgrades": ["Custom millwork", "Statement lighting"],
        "neighborhood_highlights": ["Guard-gated entry", "Trail network", "Club access"],
        "gallery_images": [
            "https://images.unsplash.com/photo-1512917774080-9991f1c4c750?auto=format&fit=crop&w=1200&q=80",
        ],
        "hoa_information": "$695/month HOA",
        "tone": "luxury, elegant, refined",
        "mls_description": "Estate scale home with gated privacy and resort-style exterior spaces.",
        "social_version": "Recently sold in Shady Canyon.",
        "luxury_version": "Private estate presentation with layered luxury amenities and refined interiors.",
    },
]

LEAD_SEED = [
    {
        "lead_name": "Jordan Lee",
        "lead_message": "I want a twilight showing and neighborhood comps.",
        "property_address": "1284 Crestline Drive",
        "agent_name": "Riz",
        "email": "jordan.lee@example.com",
        "status": "new",
        "source": "zillow",
        "budget": 1500000,
        "phone": "310-555-0141",
        "preferences": "Twilight showings, modern design, Silver Lake or Echo Park.",
        "notes": "Warm lead from Zillow. Send private showing options.",
        "reply": "Happy to coordinate a twilight showing and send recent nearby comps.",
    },
    {
        "lead_name": "Camila Ortiz",
        "lead_message": "Can you send disclosures and HOA details?",
        "property_address": "902 Harbor Pointe Avenue",
        "agent_name": "Riz",
        "email": "camila.ortiz@example.com",
        "status": "contacted",
        "source": "website",
        "budget": 1000000,
        "phone": "562-555-0194",
        "preferences": "Walkable coastal neighborhoods with outdoor space.",
        "notes": "Review HOA packet and follow up after weekend open house.",
        "reply": "I can send disclosures and the latest HOA packet today.",
    },
    {
        "lead_name": "Marcus Bennett",
        "lead_message": "I am looking for cash-flow opportunities in Orange County.",
        "property_address": "74 Mesa Verde Court",
        "agent_name": "Riz",
        "email": "marcus.bennett@example.com",
        "status": "touring",
        "source": "referral",
        "budget": 2300000,
        "phone": "949-555-0168",
        "preferences": "Orange County luxury homes with privacy and office space.",
        "notes": "Prefers weekday afternoon tours.",
        "reply": "I can share sold comps and investor-oriented alternatives that better fit cash-flow goals.",
    },
]

TASK_SEED = [
    {
        "title": "Confirm twilight showing schedule",
        "due_date": "2026-03-23T18:00:00",
        "priority": "high",
        "status": "open",
        "related_entity_type": "lead",
        "related_entity_id": 1,
        "notes": "Text Jordan Lee with two open showing windows.",
    },
    {
        "title": "Review Belmont Shore HOA packet",
        "due_date": "2026-03-23T13:00:00",
        "priority": "medium",
        "status": "in_progress",
        "related_entity_type": "listing",
        "related_entity_id": 2,
        "notes": "Prepare summary before buyer follow-up.",
    },
]

PIPELINE_SEED = [
    {
        "title": "Jordan Lee - Crestline Drive",
        "stage": "showing",
        "deal_value": 1450000,
        "probability": 0.45,
        "lead_id": 1,
        "listing_id": 1,
        "client_name": "Jordan Lee",
        "next_action": "Finalize twilight showing and send comps.",
    },
    {
        "title": "Camila Ortiz - Harbor Pointe",
        "stage": "pending",
        "deal_value": 980000,
        "probability": 0.8,
        "lead_id": 2,
        "listing_id": 2,
        "client_name": "Camila Ortiz",
        "next_action": "Contingency follow-up with lender and HOA review.",
    },
]

INVESTMENT_SEED = [
    {
        "property_price": 625000,
        "rent_estimate": 3850,
        "expenses": 1250,
        "down_payment": 125000,
        "loan_term": 30,
        "interest_rate": 6.25,
        "cap_rate": 4.99,
        "cash_flow": -477.0,
        "cash_on_cash_return": -4.58,
        "roi": -0.92,
        "monthly_mortgage_payment": 3077.0,
        "net_operating_income": 31200.0,
        "investment_summary": "Tight monthly cash flow at current financing assumptions; better as an appreciation play.",
        "recommendations": [
            "Negotiate basis or improve financing terms.",
            "Recheck taxes, insurance, and maintenance assumptions.",
        ],
    }
]


def seed_core_data(db: Session) -> None:
    team = ensure_team_control_seed(db)
    initialize_team_billing(
        db,
        team.id,
        plan_type=PLAN_POWER_AGENT if settings.single_user_mode else PLAN_TEAM_BROKER,
    )


def seed_demo_data(db: Session) -> None:
    seed_core_data(db)
    team = ensure_team_control_seed(db, seed_default_agents=True)
    if db.query(User).count() == 0:
        demo_password_hash = get_password_hash("OpenSourceDemoPass!42")
        seed_users = [
            User(username="demo-owner", full_name="Demo Owner", email="demo.owner@example.test", team_id=team.id, role="broker", hashed_password=demo_password_hash, is_active=True, is_superuser=True),
        ] if settings.single_user_mode else [
            User(username="demo-owner", full_name="Demo Owner", email="demo.owner@example.test", team_id=team.id, role="broker", hashed_password=demo_password_hash, is_active=True, is_superuser=True),
            User(username="demo-lead", full_name="Demo Team Lead", email="demo.lead@example.test", team_id=team.id, role="team_lead", hashed_password=demo_password_hash, is_active=True),
            User(username="demo-agent", full_name="Demo Agent", email="demo.agent@example.test", team_id=team.id, role="agent", hashed_password=demo_password_hash, is_active=True),
            User(username="demo-associate", full_name="Demo Associate", email="demo.associate@example.test", team_id=team.id, role="agent", hashed_password=demo_password_hash, is_active=True),
        ]
        db.add_all(seed_users)
        db.commit()
    default_user = db.query(User).order_by(User.id.asc()).first()
    broker = db.query(User).filter(User.role == "broker").order_by(User.id.asc()).first()
    owner = broker or default_user
    team_id = owner.team_id if owner is not None else None
    owner_user_id = owner.id if owner is not None else None

    if db.query(Listing).count() == 0:
        db.add_all(Listing(**listing, team_id=team_id) for listing in LISTING_SEED)

    if db.query(Lead).count() == 0:
        db.add_all(Lead(**lead, team_id=team_id) for lead in LEAD_SEED)

    if db.query(Task).count() == 0:
        for task in TASK_SEED:
            task_data = {**task}
            task_data["due_date"] = datetime.fromisoformat(task_data["due_date"])
            task_data["team_id"] = team_id
            task_data["owner_user_id"] = owner_user_id
            db.add(Task(**task_data))

    if db.query(PipelineItem).count() == 0:
        db.add_all(PipelineItem(**item, team_id=team_id) for item in PIPELINE_SEED)

    if db.query(Investment).count() == 0:
        db.add_all(
            Investment(
                **investment,
                team_id=team_id,
                owner_user_id=owner_user_id,
            )
            for investment in INVESTMENT_SEED
        )

    db.commit()

    if team_id is not None:
        for listing in db.query(Listing).filter(Listing.team_id.is_(None)).all():
            listing.team_id = team_id

    for investment in db.query(Investment).all():
        if investment.team_id is None:
            investment.team_id = team_id
        if investment.owner_user_id is None:
            investment.owner_user_id = owner_user_id

    for item in db.query(PipelineItem).all():
        if item.team_id is None:
            item.team_id = team_id

    agents = list_team_agents(db, team_id) if team_id is not None else []
    for task in db.query(Task).all():
        if task.team_id is None:
            task.team_id = team_id
        if task.owner_user_id is None:
            task.owner_user_id = owner_user_id

    status_map = {"follow_up": "contacted", "qualified": "touring"}
    for lead in db.query(Lead).all():
        if lead.team_id is None:
            lead.team_id = team_id
        if lead.status in status_map:
            lead.status = status_map[lead.status]
        if lead.notes is None:
            lead.notes = ""
        if lead.preferences is None:
            lead.preferences = ""
        if agents and (settings.single_user_mode or lead.assigned_agent_id is None):
            assigned_agent = agents[0] if settings.single_user_mode else agents[(max(lead.id, 1) - 1) % len(agents)]
            lead.assigned_agent_id = assigned_agent.id
            lead.assigned_agent_email = assigned_agent.email
            lead.agent_name = assigned_agent.name
    db.commit()
