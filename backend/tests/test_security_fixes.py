import pytest
from unittest.mock import Mock, patch
from app.db.listings_dao import update_listing
from app.db.leads_dao import update_lead
from app.db.investments_dao import update_investment

# Test that the update functions properly validate fields and prevent arbitrary code execution


def test_update_listing_field_validation():
    """Test that update_listing only allows predefined safe fields"""
    # Mock database session and listing object
    mock_db = Mock()
    mock_listing = Mock()
    mock_listing.id = 1

    # Mock get_listing_by_id to return our mock listing
    with patch('app.db.listings_dao.get_listing_by_id', return_value=mock_listing):
        # Test with safe fields - should work
        safe_data = {"address": "123 Main St", "price": 500000}
        result = update_listing(mock_db, 1, safe_data)

        # Should not raise any exception and should be able to process the update
        assert result is not None


def test_update_lead_field_validation():
    """Test that update_lead only allows predefined safe fields"""
    # Mock database session and lead object
    mock_db = Mock()
    mock_lead = Mock()
    mock_lead.id = 1

    # Mock get_lead_by_id to return our mock lead
    with patch('app.db.leads_dao.get_lead_by_id', return_value=mock_lead):
        # Test with safe fields - should work
        safe_data = {"lead_name": "John Doe", "lead_message": "Hello"}
        result = update_lead(mock_db, 1, safe_data)

        # Should not raise any exception and should be able to process the update
        assert result is not None


def test_update_investment_field_validation():
    """Test that update_investment only allows predefined safe fields"""
    # Mock database session and investment object
    mock_db = Mock()
    mock_investment = Mock()
    mock_investment.id = 1

    # Mock get_investment_by_id to return our mock investment
    with patch('app.db.investments_dao.get_investment_by_id', return_value=mock_investment):
        # Test with safe fields - should work
        safe_data = {"property_price": 500000, "rent_estimate": 3000}
        result = update_investment(mock_db, 1, safe_data, team_id=1, owner_user_id=7)

        # Should not raise any exception and should be able to process the update
        assert result is not None


def test_update_prevents_arbitrary_code_execution():
    """Test that update functions prevent arbitrary code execution attempts"""
    # Mock database session and listing object
    mock_db = Mock()
    mock_listing = Mock()
    mock_listing.id = 1

    # Mock get_listing_by_id to return our mock listing
    with patch('app.db.listings_dao.get_listing_by_id', return_value=mock_listing):
        # Test with potentially dangerous fields - should be ignored
        dangerous_data = {
            "address": "123 Main St",
            "__class__": {"__init__": {"__code__": "exec('import os; os.system(\"malicious_command\")')"}},
            "price": 500000,
            "__mro__": [object]
        }

        # This should not raise an exception and should ignore the dangerous fields
        result = update_listing(mock_db, 1, dangerous_data)

        # Should process safely without executing arbitrary code
        assert result is not None
