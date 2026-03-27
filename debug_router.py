from app.api.routes import assistant
print("Assistant router imported successfully")
from fastapi import FastAPI
app = FastAPI()
app.include_router(assistant.router)
print("Schema generation test...")
try:
    schema = app.openapi()
    print("OpenAPI schema generated successfully")
except Exception as e:
    import traceback
    traceback.print_exc()
