from sqlalchemy.orm import Session
from app.models.investment import Investment


def get_investment_by_id(
    db: Session,
    investment_id: int,
    *,
    team_id: int,
    owner_user_id: int,
) -> Investment | None:
    return (
        db.query(Investment)
        .filter(
            Investment.id == investment_id,
            Investment.team_id == team_id,
            Investment.owner_user_id == owner_user_id,
        )
        .first()
    )


def get_all_investments(db: Session, *, team_id: int, owner_user_id: int) -> list[Investment]:
    return (
        db.query(Investment)
        .filter(Investment.team_id == team_id, Investment.owner_user_id == owner_user_id)
        .order_by(Investment.created_at.desc())
        .all()
    )


def create_investment(
    db: Session,
    investment_data: dict,
    *,
    team_id: int,
    owner_user_id: int,
) -> Investment:
    investment = Investment(**investment_data, team_id=team_id, owner_user_id=owner_user_id)
    db.add(investment)
    db.commit()
    db.refresh(investment)
    return investment


def update_investment(
    db: Session,
    investment_id: int,
    update_data: dict,
    *,
    team_id: int,
    owner_user_id: int,
) -> Investment | None:
    investment = get_investment_by_id(
        db,
        investment_id,
        team_id=team_id,
        owner_user_id=owner_user_id,
    )
    if investment is None:
        return None

    # Define allowed fields for updates
    allowed_fields = {
        'property_price', 'rent_estimate', 'expenses', 'down_payment', 'loan_term',
        'interest_rate', 'cap_rate', 'cash_flow', 'cash_on_cash_return', 'roi',
        'monthly_mortgage_payment', 'net_operating_income', 'investment_summary',
        'recommendations'
    }

    # Validate and sanitize input data
    for key, value in update_data.items():
        # Skip any field that's not in our allowed list to prevent arbitrary code execution
        if key in allowed_fields:
            # Basic sanitization - ensure we don't allow dangerous attributes
            if hasattr(investment, key):
                setattr(investment, key, value)

    db.commit()
    db.refresh(investment)
    return investment


def delete_investment(
    db: Session,
    investment_id: int,
    *,
    team_id: int,
    owner_user_id: int,
) -> bool:
    investment = get_investment_by_id(
        db,
        investment_id,
        team_id=team_id,
        owner_user_id=owner_user_id,
    )
    if investment is None:
        return False

    db.delete(investment)
    db.commit()
    return True
