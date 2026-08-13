#!/usr/bin/env python3
"""
smoke_test.py — Manually trigger a real Mesh API LLM call to verify the integration.
This is meant to be run manually before submission, not in CI, to conserve rate limits.
"""
import asyncio
import os
import sys
import uuid
from dotenv import load_dotenv

async def main():
    load_dotenv()
    
    api_key = os.getenv("MESH_API_KEY")
    langchain_key = os.getenv("LANGCHAIN_API_KEY")
    
    if not api_key:
        print("ERROR: MESH_API_KEY is not set in .env")
        sys.exit(1)
    if not langchain_key:
        print("ERROR: LANGCHAIN_API_KEY is not set in .env")
        sys.exit(1)
        
    print(f"Running Smoke Test for Agent Graph...")
    
    # Import here so that config setup runs first
    from app.agent.graph import run_recommendation_agent
    
    # Fetch a real user to avoid Foreign Key constraint violations
    from app.db.session import AsyncSessionLocal
    from app.db.models import User
    from sqlalchemy import select
    
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(User).where(User.email == 'mlops_demo@test.com'))
        user = result.scalars().first()
        
    if not user:
        print("ERROR: No users in the database! Run 'python scripts/seed_demo_users.py' first.")
        sys.exit(1)
        
    test_user_id = user.id
    print(f"Testing with user: {user.email} (ID: {test_user_id})")
    
    try:
        rec_id = await run_recommendation_agent(test_user_id, trigger_reason="smoke_test")
        print("\n[SUCCESS] Graph completed.")
        if rec_id:
            print(f"> Recommendation ID generated: {rec_id}")
            
            # Fetch the generated recommendation to print it
            from app.db.models import Recommendation
            async with AsyncSessionLocal() as db:
                rec_result = await db.execute(select(Recommendation).where(Recommendation.id == rec_id))
                rec = rec_result.scalars().first()
                if rec:
                    print(f"\n--- GENERATED RECOMMENDATION NARRATIVE ---")
                    print(rec.narrative)
                    print(f"------------------------------------------\n")
        else:
            print("> Graph completed without writing to DB (expected if no history).")
        print("\n-> Check LangSmith for a new trace named 'recommendation_agent_run'!")
    except Exception as e:
        print(f"\n[FAILED] graph execution:")
        print(e)
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
