from sqlalchemy.orm import Session

from app.models.task import Task


def get_task_by_id(db: Session, task_id: int) -> Task | None:
    return db.query(Task).filter(Task.id == task_id).first()


def get_all_tasks(db: Session) -> list[Task]:
    return db.query(Task).order_by(Task.due_date.asc()).all()


def create_task(db: Session, task_data: dict) -> Task:
    task = Task(**task_data)
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def update_task(db: Session, task_id: int, update_data: dict) -> Task | None:
    task = get_task_by_id(db, task_id)
    if task is None:
        return None

    allowed_fields = {
        "title",
        "due_date",
        "priority",
        "status",
        "review_state",
        "recurring_rule",
        "related_entity_type",
        "related_entity_id",
        "origin_type",
        "origin_id",
        "origin_title",
        "origin_action_path",
        "notes",
    }
    for key, value in update_data.items():
        if key in allowed_fields and hasattr(task, key):
            setattr(task, key, value)

    db.commit()
    db.refresh(task)
    return task


def delete_task(db: Session, task_id: int) -> bool:
    task = get_task_by_id(db, task_id)
    if task is None:
        return False

    db.delete(task)
    db.commit()
    return True
