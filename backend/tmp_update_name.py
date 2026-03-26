
from sqlalchemy import create_client, text
from sqlalchemy.orm import sessionmaker
from app.db.session import SessionLocal
from app.models.assistant_preference import AssistantPreference

def update_assistant_name():
    db = SessionLocal()
    try:
        # Update all preferences that are still 'Avery' to 'Ziza'
        updated_count = db.query(AssistantPreference).filter(AssistantPreference.assistant_name == 'Avery').update({"assistant_name": "Ziza"})
        db.commit()
        print(f"Updated {updated_count} assistant preference records to 'Ziza'.")
    except Exception as e:
        db.rollback()
        print(f"Error updating records: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    update_assistant_name()
