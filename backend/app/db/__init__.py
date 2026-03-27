# Database DAOs - Data Access Objects
from .listings_dao import (
    get_listing_by_id,
    get_all_listings,
    create_listing,
    update_listing,
    delete_listing,
)

from .leads_dao import (
    get_lead_by_id,
    get_all_leads,
    create_lead,
    update_lead,
    delete_lead,
)
from .lead_interactions_dao import (
    create_lead_interaction,
    get_interactions_for_lead,
    get_interaction_by_external_id,
    update_interaction_metadata,
)
from .lead_notes_dao import (
    create_lead_note,
    get_notes_for_lead,
    update_lead_note,
    delete_lead_note,
    search_lead_notes,
)
from .tasks_dao import (
    get_task_by_id,
    get_all_tasks,
    create_task,
    update_task,
    delete_task,
)
from .pipeline_dao import (
    get_pipeline_item_by_id,
    get_all_pipeline_items,
    create_pipeline_item,
    update_pipeline_item,
    delete_pipeline_item,
)
from .mls_opportunities_dao import (
    get_mls_opportunity_by_id,
    get_mls_opportunity_by_mls_id,
    get_all_mls_opportunities,
    create_mls_opportunity,
    update_mls_opportunity,
)

from .investments_dao import (
    get_investment_by_id,
    get_all_investments,
    create_investment,
    update_investment,
    delete_investment,
)

# History functions (for now - may be replaced with database-backed version)
from .history import save_generation_history, get_generation_history, get_recent_history

__all__ = [
    # Listings
    "get_listing_by_id",
    "get_all_listings",
    "create_listing",
    "update_listing",
    "delete_listing",
    # Leads
    "get_lead_by_id",
    "get_all_leads",
    "create_lead",
    "update_lead",
    "delete_lead",
    "create_lead_interaction",
    "get_interactions_for_lead",
    "get_interaction_by_external_id",
    "update_interaction_metadata",
    # Lead Notes
    "create_lead_note",
    "get_notes_for_lead",
    "update_lead_note",
    "delete_lead_note",
    "search_lead_notes",
    # Tasks
    "get_task_by_id",
    "get_all_tasks",
    "create_task",
    "update_task",
    "delete_task",
    # Pipeline
    "get_pipeline_item_by_id",
    "get_all_pipeline_items",
    "create_pipeline_item",
    "update_pipeline_item",
    "delete_pipeline_item",
    # MLS Opportunities
    "get_mls_opportunity_by_id",
    "get_mls_opportunity_by_mls_id",
    "get_all_mls_opportunities",
    "create_mls_opportunity",
    "update_mls_opportunity",
    # Investments
    "get_investment_by_id",
    "get_all_investments",
    "create_investment",
    "update_investment",
    "delete_investment",
    # History
    "save_generation_history",
    "get_generation_history",
    "get_recent_history",
]
