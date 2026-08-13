#!/usr/bin/env python3
"""
scripts/seed_demo_users.py
Seeds two users (Python beginner vs MLOps expert) with realistic historical event data 
so the AI recommendation differences are instantly obvious during a live demo.
"""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from app.db.session import AsyncSessionLocal
from app.db.models import User, Event, Product, EventType, UserRole
from app.auth.dependencies import hash_password

async def main():
    async with AsyncSessionLocal() as db:
        print("🌱 Seeding demo users...")
        
        # 1. Ensure products exist to reference
        result = await db.execute(select(Product))
        products = result.scalars().all()
        if not products:
            print("❌ No products found in DB. Please run 'python -m app.products.seed' first.")
            return

        # Find some relevant products
        python_products = [p for p in products if "Python" in p.title or "Beginner" in p.level]
        mlops_products = [p for p in products if "MLOps" in p.title or "LLM" in p.title or "Advanced" in p.level]
        
        if not python_products or not mlops_products:
            print("⚠️ Warning: Could not find strict matching products for Python/MLOps. Using generic ones.")
            python_products = products[:3]
            mlops_products = products[-3:]

        now = datetime.now(timezone.utc)
        
        # 2. Seed User A (Python Beginner)
        email_a = "python_demo@test.com"
        result_a = await db.execute(select(User).where(User.email == email_a))
        user_a = result_a.scalars().first()
        if not user_a:
            user_a = User(
                email=email_a,
                full_name="Alice (Python Beginner)",
                hashed_password=hash_password("demo123"),
                role=UserRole.user,
            )
            db.add(user_a)
            await db.commit()
            print(f"✅ Created {email_a}")

        # Seed Events for User A (spread over last 3 days)
        for i in range(5):
            days_ago = 3 - i if i < 3 else 0
            ev_time = now - timedelta(days=days_ago, hours=i)
            prod = python_products[i % len(python_products)]
            db.add(Event(
                user_id=user_a.id,
                event_type=EventType.product_view,
                product_id=prod.id,
                metadata={"time_spent_seconds": 45 + (i * 10)},
                created_at=ev_time
            ))
        db.add(Event(
            user_id=user_a.id,
            event_type=EventType.search,
            search_query="python for beginners",
            metadata={},
            created_at=now - timedelta(hours=1)
        ))

        # 3. Seed User B (MLOps Expert)
        email_b = "mlops_demo@test.com"
        result_b = await db.execute(select(User).where(User.email == email_b))
        user_b = result_b.scalars().first()
        if not user_b:
            user_b = User(
                email=email_b,
                full_name="Bob (MLOps Expert)",
                hashed_password=hash_password("demo123"),
                role=UserRole.user,
            )
            db.add(user_b)
            await db.commit()
            print(f"✅ Created {email_b}")

        # Seed Events for User B (spread over last 2 days)
        for i in range(6):
            days_ago = 2 if i < 3 else 1
            ev_time = now - timedelta(days=days_ago, minutes=i*30)
            prod = mlops_products[i % len(mlops_products)]
            db.add(Event(
                user_id=user_b.id,
                event_type=EventType.product_view,
                product_id=prod.id,
                metadata={"time_spent_seconds": 120 + (i * 20)},
                created_at=ev_time
            ))
        db.add(Event(
            user_id=user_b.id,
            event_type=EventType.search,
            search_query="productionize LLM infrastructure",
            metadata={},
            created_at=now - timedelta(minutes=15)
        ))

        await db.commit()
        print("✅ Demo events injected successfully.")
        print("\nDemo Accounts:")
        print("1. python_demo@test.com / demo123")
        print("2. mlops_demo@test.com / demo123")

if __name__ == "__main__":
    asyncio.run(main())
