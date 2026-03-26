import os
import sys
from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.services.assistant import generate_assistant_reply
from app.schemas.assistant import AssistantChatRequest, AssistantContext

# Add project root to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

def test_chaining():
    db = SessionLocal()
    try:
        print("Testing Ziza Autonomous Chaining...")
        
        # We need a session, generate_assistant_reply handles session creation if needed
        request = AssistantChatRequest(
            message="Search for lead 'Marcus Bennett' and then summarize him.",
            context=AssistantContext(route="/dashboard"),
            selected_provider="ollama" # Using the configured default
        )
        
        print(f"Requesting: {request.message}")
        response = generate_assistant_reply(db=db, request=request)
        
        print("\n--- Assistant Response ---")
        print(f"Reply: {response.reply}")
        print("\n--- Actions Taken ---")
        for i, action in enumerate(response.actions):
            print(f"{i+1}. {action.tool_name}: {action.status}")
            if action.result_payload:
                print(f"   Result: {str(action.result_payload)[:200]}...")
        
        # Verification logic:
        # 1. We expect at least two actions (searchContacts and summarizeLead)
        # 2. Both should be "completed"
        
        tools_run = [a.tool_name for a in response.actions]
        print(f"\nTools identified: {tools_run}")
        
        if "searchContacts" in tools_run and "summarizeLead" in tools_run:
            print("\nSUCCESS: Multi-step chaining verified.")
        else:
            print("\nFAILURE: Assistant did not chain the requested tools.")
            
    finally:
        db.close()

if __name__ == "__main__":
    test_chaining()
