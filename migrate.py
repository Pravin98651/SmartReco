import asyncio
from app.db.session import engine
from sqlalchemy import text

async def run_migrations():
    async with engine.begin() as conn:
        # Add interest_profile to users if it doesn't exist
        try:
            await conn.execute(text("ALTER TABLE users ADD COLUMN interest_profile JSONB NOT NULL DEFAULT '{}'::jsonb;"))
            print("Added interest_profile to users")
        except Exception as e:
            print(f"Skipped users table alter: {e}")
            
        # Add llm_calls_made to recommendations if it doesn't exist
        try:
            await conn.execute(text("ALTER TABLE recommendations ADD COLUMN llm_calls_made INTEGER NOT NULL DEFAULT 0;"))
            print("Added llm_calls_made to recommendations")
        except Exception as e:
            print(f"Skipped recommendations table alter: {e}")

if __name__ == "__main__":
    asyncio.run(run_migrations())
