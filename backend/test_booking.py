import os
import sys
from sqlalchemy.orm import Session
from app.core.database import SessionLocal, engine
from app.services.assistant import (
    generate_assistant_reply, 
    confirm_appointment_slot_service,
    _serialize_message
)
from app.schemas.assistant import AssistantChatRequest, AssistantContext
from app.models import AssistantMessage, AssistantAction

# Add project root to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

def test_booking_flow():
    db = SessionLocal()
    try:
        print("Testing Ziza Booking Flow...")
        
        # 1. Propose slots
        request = AssistantChatRequest(
            message="Propose some appointment slots for Marcus Bennett for showing 74 Mesa Verde Court.",
            context=AssistantContext(route="/leads/3", entity_type="lead", entity_id=3),
            selected_provider="ollama"
        )
        
        print(f"Requesting: {request.message}")
        response = generate_assistant_reply(db=db, request=request)
        
        print(f"Assistant: {response.reply}")
        
        # 2. Identify the slot proposal action
        propose_action = None
        for action in response.actions:
            print(f"Action: {action.tool_name} - Status: {action.status}")
            if action.error_message:
                print(f"Error: {action.error_message}")
            if action.status == "failed":
                print(f"Payload: {action.result_payload}")
            if action.tool_name == "proposeAppointmentSlots":
                propose_action = action
                break
        
        if not propose_action:
            print("FAILURE: Assistant did not propose slots.")
            return

        print(f"Proposal Action Found: {propose_action.id} - Status: {propose_action.status}")
        
        # 3. Confirm a slot (Manual confirmation step simulate)
        print("Confirming slot index 0...")
        confirm_result = confirm_appointment_slot_service(
            db=db,
            session_id=response.session_id,
            action_id=propose_action.id,
            slot_index=0
        )
        
        if confirm_result and confirm_result.status == "completed":
            print(f"SUCCESS: Slot confirmed. Title: {confirm_result.title}")
            print(f"Result Payload: {confirm_result.result_payload}")
        else:
            print(f"FAILURE: Confirmation failed. Status: {confirm_result.status if confirm_result else 'None'}")
            
    finally:
        db.close()

if __name__ == "__main__":
    test_booking_flow()
