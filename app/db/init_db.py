"""
app/db/init_db.py — Creates all tables and seeds the catalog with
30+ AI/ML/Data Science courses. Also bootstraps Qdrant collection.
Called once during FastAPI lifespan startup.
"""
import logging
import uuid

from passlib.context import CryptContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Base, Product, User, UserRole
from app.db.session import engine, AsyncSessionLocal

logger = logging.getLogger(__name__)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ─── Seed catalog ────────────────────────────────────────────────────────────
SEED_PRODUCTS = [
    {
        "title": "Complete Machine Learning & Data Science Bootcamp 2025",
        "description": "Master Python, NumPy, Pandas, Matplotlib, Scikit-learn, and build real ML projects. Covers supervised, unsupervised learning, and model deployment.",
        "category": "Machine Learning",
        "price": 12.99,
        "instructor": "Dr. Angela Yu",
        "level": "Beginner",
        "duration_hours": 43.5,
        "tags": ["python", "machine-learning", "data-science", "scikit-learn", "numpy"],
        "image_url": "https://images.unsplash.com/photo-1555949963-ff9fe0c870eb?w=400",
        "rating": 4.7,
        "enrollment_count": 145200,
    },
    {
        "title": "Deep Learning Specialization with TensorFlow & Keras",
        "description": "Comprehensive deep learning course covering CNNs, RNNs, LSTMs, transformers, and deployment on cloud platforms.",
        "category": "Deep Learning",
        "price": 15.99,
        "instructor": "Andrew Ng",
        "level": "Intermediate",
        "duration_hours": 56.0,
        "tags": ["deep-learning", "tensorflow", "keras", "neural-networks", "cnn", "rnn"],
        "image_url": "https://images.unsplash.com/photo-1677442135703-1787eea5ce01?w=400",
        "rating": 4.9,
        "enrollment_count": 312000,
    },
    {
        "title": "Agentic AI: Build LangGraph Agents from Scratch",
        "description": "Build production-grade AI agents using LangGraph. Learn state machines, multi-agent orchestration, tool calling, and RAG pipelines.",
        "category": "Agentic AI",
        "price": 19.99,
        "instructor": "Harrison Chase",
        "level": "Advanced",
        "duration_hours": 28.0,
        "tags": ["langgraph", "langchain", "agents", "agentic-ai", "llm", "rag"],
        "image_url": "https://images.unsplash.com/photo-1620712943543-bcc4688e7485?w=400",
        "rating": 4.8,
        "enrollment_count": 45300,
    },
    {
        "title": "RAG & Vector Databases: Build Semantic Search Systems",
        "description": "Master Retrieval Augmented Generation, vector embeddings, Qdrant, Pinecone, and ChromaDB. Build production RAG pipelines grounded in real knowledge bases.",
        "category": "Agentic AI",
        "price": 17.99,
        "instructor": "Krish Naik",
        "level": "Intermediate",
        "duration_hours": 22.5,
        "tags": ["rag", "vector-database", "qdrant", "embeddings", "semantic-search", "langchain"],
        "image_url": "https://images.unsplash.com/photo-1558494949-ef010cbdcc31?w=400",
        "rating": 4.7,
        "enrollment_count": 38900,
    },
    {
        "title": "Natural Language Processing with Transformers",
        "description": "From tokenization to fine-tuning BERT, GPT, and T5. Build text classifiers, summarizers, and question-answering systems using HuggingFace.",
        "category": "NLP",
        "price": 14.99,
        "instructor": "Sebastian Ruder",
        "level": "Intermediate",
        "duration_hours": 35.0,
        "tags": ["nlp", "transformers", "huggingface", "bert", "gpt", "text-classification"],
        "image_url": "https://images.unsplash.com/photo-1516110833967-0b5716ca1387?w=400",
        "rating": 4.8,
        "enrollment_count": 92100,
    },
    {
        "title": "Python for Data Analysis: Pandas & NumPy Masterclass",
        "description": "Go from zero to hero with Pandas and NumPy. Data wrangling, aggregation, time-series analysis, and integration with visualization libraries.",
        "category": "Data Science",
        "price": 9.99,
        "instructor": "Jose Portilla",
        "level": "Beginner",
        "duration_hours": 19.5,
        "tags": ["python", "pandas", "numpy", "data-analysis", "data-science"],
        "image_url": "https://images.unsplash.com/photo-1551288049-bebda4e38f71?w=400",
        "rating": 4.6,
        "enrollment_count": 187000,
    },
    {
        "title": "OpenAI API Masterclass: GPT-4, Assistants & Function Calling",
        "description": "Build real applications with OpenAI APIs. Covers GPT-4, embeddings, DALL-E, Whisper, Assistants API, function calling, and streaming responses.",
        "category": "LLM Engineering",
        "price": 18.99,
        "instructor": "Andrej Karpathy",
        "level": "Intermediate",
        "duration_hours": 24.0,
        "tags": ["openai", "gpt-4", "llm", "api", "function-calling", "assistants"],
        "image_url": "https://images.unsplash.com/photo-1686191128892-3b37add4c844?w=400",
        "rating": 4.9,
        "enrollment_count": 71200,
    },
    {
        "title": "MLOps: Deploy Machine Learning Models at Scale",
        "description": "End-to-end MLOps — model versioning with MLflow, CI/CD pipelines, Kubernetes deployment, monitoring with Evidently, and feature stores.",
        "category": "MLOps",
        "price": 21.99,
        "instructor": "Chip Huyen",
        "level": "Advanced",
        "duration_hours": 38.0,
        "tags": ["mlops", "mlflow", "kubernetes", "docker", "ci-cd", "model-deployment"],
        "image_url": "https://images.unsplash.com/photo-1667372393119-3d4c48d07fc9?w=400",
        "rating": 4.7,
        "enrollment_count": 28500,
    },
    {
        "title": "Computer Vision with PyTorch: From CNN to Diffusion Models",
        "description": "Build image classifiers, object detectors (YOLO), segmentation models, and generative models. Covers Stable Diffusion and ControlNet.",
        "category": "Computer Vision",
        "price": 16.99,
        "instructor": "Jeremy Howard",
        "level": "Intermediate",
        "duration_hours": 44.5,
        "tags": ["computer-vision", "pytorch", "cnn", "yolo", "diffusion-models", "image-classification"],
        "image_url": "https://images.unsplash.com/photo-1507146426996-ef05306b995a?w=400",
        "rating": 4.8,
        "enrollment_count": 54700,
    },
    {
        "title": "Reinforcement Learning: From Q-Learning to PPO",
        "description": "Master RL fundamentals through hands-on projects. Covers Markov Decision Processes, Q-Learning, Deep Q-Networks, Policy Gradient, and PPO.",
        "category": "Reinforcement Learning",
        "price": 22.99,
        "instructor": "David Silver",
        "level": "Advanced",
        "duration_hours": 32.0,
        "tags": ["reinforcement-learning", "q-learning", "dqn", "ppo", "openai-gym", "policy-gradient"],
        "image_url": "https://images.unsplash.com/photo-1485827404703-89b55fcc595e?w=400",
        "rating": 4.6,
        "enrollment_count": 22100,
    },
    {
        "title": "SQL for Data Scientists: Advanced Queries & Analytics",
        "description": "Go beyond basics — window functions, CTEs, query optimization, and analytical SQL patterns used in production data pipelines.",
        "category": "Data Engineering",
        "price": 11.99,
        "instructor": "Mode Analytics",
        "level": "Intermediate",
        "duration_hours": 16.0,
        "tags": ["sql", "data-engineering", "analytics", "postgresql", "window-functions", "cte"],
        "image_url": "https://images.unsplash.com/photo-1544383835-bda2bc66a55d?w=400",
        "rating": 4.5,
        "enrollment_count": 109000,
    },
    {
        "title": "Apache Spark & PySpark: Big Data Processing",
        "description": "Process terabytes of data with Spark. Covers RDDs, DataFrames, Spark SQL, Streaming, and deployment on Databricks and AWS EMR.",
        "category": "Data Engineering",
        "price": 18.99,
        "instructor": "Frank Kane",
        "level": "Intermediate",
        "duration_hours": 41.0,
        "tags": ["spark", "pyspark", "big-data", "databricks", "hadoop", "data-engineering"],
        "image_url": "https://images.unsplash.com/photo-1558494949-ef010cbdcc31?w=400",
        "rating": 4.5,
        "enrollment_count": 67300,
    },
    {
        "title": "LLM Fine-Tuning: LoRA, QLoRA & RLHF",
        "description": "Fine-tune large language models efficiently using LoRA and QLoRA. Covers RLHF, DPO, instruction tuning, and deployment with vLLM.",
        "category": "LLM Engineering",
        "price": 24.99,
        "instructor": "Tim Dettmers",
        "level": "Advanced",
        "duration_hours": 27.0,
        "tags": ["llm", "fine-tuning", "lora", "qlora", "rlhf", "huggingface", "vllm"],
        "image_url": "https://images.unsplash.com/photo-1620712943543-bcc4688e7485?w=400",
        "rating": 4.9,
        "enrollment_count": 31800,
    },
    {
        "title": "Statistics for Data Science: Bayesian & Frequentist Approaches",
        "description": "Build deep statistical intuition. Covers probability, hypothesis testing, Bayesian inference, regression, and A/B testing with Python.",
        "category": "Statistics",
        "price": 10.99,
        "instructor": "StatQuest",
        "level": "Beginner",
        "duration_hours": 25.0,
        "tags": ["statistics", "probability", "bayesian", "hypothesis-testing", "regression", "data-science"],
        "image_url": "https://images.unsplash.com/photo-1509228468518-180dd4864904?w=400",
        "rating": 4.7,
        "enrollment_count": 143000,
    },
    {
        "title": "Prompt Engineering & LLM Applications",
        "description": "Master advanced prompting techniques: chain-of-thought, few-shot, retrieval-augmented generation, and building LLM-powered apps with LangChain.",
        "category": "LLM Engineering",
        "price": 13.99,
        "instructor": "Isa Fulford",
        "level": "Beginner",
        "duration_hours": 12.0,
        "tags": ["prompt-engineering", "llm", "langchain", "chatgpt", "few-shot", "chain-of-thought"],
        "image_url": "https://images.unsplash.com/photo-1686191128892-3b37add4c844?w=400",
        "rating": 4.8,
        "enrollment_count": 215000,
    },
    {
        "title": "Kubernetes for ML Engineers",
        "description": "Deploy and scale ML workloads on Kubernetes. Covers pods, deployments, Helm charts, Kubeflow, and auto-scaling inference endpoints.",
        "category": "MLOps",
        "price": 19.99,
        "instructor": "Bret Fisher",
        "level": "Advanced",
        "duration_hours": 30.0,
        "tags": ["kubernetes", "mlops", "docker", "kubeflow", "deployment", "devops"],
        "image_url": "https://images.unsplash.com/photo-1667372393119-3d4c48d07fc9?w=400",
        "rating": 4.6,
        "enrollment_count": 19800,
    },
    {
        "title": "Data Visualization with Python: Matplotlib, Seaborn & Plotly",
        "description": "Create stunning interactive dashboards and static visualizations. Covers exploratory data analysis, storytelling with data, and Dash apps.",
        "category": "Data Science",
        "price": 8.99,
        "instructor": "Jose Portilla",
        "level": "Beginner",
        "duration_hours": 14.5,
        "tags": ["data-visualization", "matplotlib", "seaborn", "plotly", "dash", "eda"],
        "image_url": "https://images.unsplash.com/photo-1551288049-bebda4e38f71?w=400",
        "rating": 4.5,
        "enrollment_count": 98700,
    },
    {
        "title": "Time Series Forecasting with Python",
        "description": "Master ARIMA, Prophet, LSTM, and Temporal Fusion Transformer for production-grade time series forecasting across finance, supply chain, and IoT.",
        "category": "Machine Learning",
        "price": 15.99,
        "instructor": "Jason Brownlee",
        "level": "Intermediate",
        "duration_hours": 28.5,
        "tags": ["time-series", "forecasting", "arima", "prophet", "lstm", "machine-learning"],
        "image_url": "https://images.unsplash.com/photo-1611974789855-9c2a0a7236a3?w=400",
        "rating": 4.6,
        "enrollment_count": 41200,
    },
    {
        "title": "Multi-Agent Systems: AutoGen, CrewAI & LangGraph",
        "description": "Build complex multi-agent workflows where AI agents collaborate, delegate, and debate. Covers AutoGen, CrewAI, and LangGraph orchestration patterns.",
        "category": "Agentic AI",
        "price": 23.99,
        "instructor": "Krish Naik",
        "level": "Advanced",
        "duration_hours": 21.0,
        "tags": ["multi-agent", "autogen", "crewai", "langgraph", "agentic-ai", "llm-orchestration"],
        "image_url": "https://images.unsplash.com/photo-1620712943543-bcc4688e7485?w=400",
        "rating": 4.8,
        "enrollment_count": 27600,
    },
    {
        "title": "Feature Engineering for Machine Learning",
        "description": "Transform raw data into powerful features. Covers encoding, scaling, feature selection, interaction terms, target encoding, and automated feature engineering.",
        "category": "Machine Learning",
        "price": 12.99,
        "instructor": "Soledad Galli",
        "level": "Intermediate",
        "duration_hours": 23.0,
        "tags": ["feature-engineering", "machine-learning", "data-science", "sklearn", "preprocessing"],
        "image_url": "https://images.unsplash.com/photo-1555949963-ff9fe0c870eb?w=400",
        "rating": 4.7,
        "enrollment_count": 56800,
    },
    {
        "title": "Graph Neural Networks: PyTorch Geometric",
        "description": "Understand and implement GNNs for node classification, link prediction, and graph generation. Covers GCN, GAT, GraphSAGE, and molecular property prediction.",
        "category": "Deep Learning",
        "price": 20.99,
        "instructor": "Petar Veličković",
        "level": "Advanced",
        "duration_hours": 26.0,
        "tags": ["graph-neural-networks", "pytorch-geometric", "gnn", "deep-learning", "graph-ml"],
        "image_url": "https://images.unsplash.com/photo-1516110833967-0b5716ca1387?w=400",
        "rating": 4.7,
        "enrollment_count": 14900,
    },
    {
        "title": "Recommendation Systems: Collaborative Filtering to Neural CF",
        "description": "Build production recommendation engines. Covers matrix factorization, ALS, deep learning recommenders, and real-time serving with Feast.",
        "category": "Machine Learning",
        "price": 16.99,
        "instructor": "Frank Kane",
        "level": "Intermediate",
        "duration_hours": 24.0,
        "tags": ["recommendation-systems", "collaborative-filtering", "matrix-factorization", "neural-cf", "feast"],
        "image_url": "https://images.unsplash.com/photo-1611162617474-5b21e879e113?w=400",
        "rating": 4.6,
        "enrollment_count": 33400,
    },
    {
        "title": "FastAPI: Build Production REST APIs with Python",
        "description": "Build async REST APIs with FastAPI. Covers Pydantic, SQLAlchemy, authentication, testing with pytest, and deployment on Docker and Railway.",
        "category": "Backend Engineering",
        "price": 11.99,
        "instructor": "Sebastián Ramírez",
        "level": "Intermediate",
        "duration_hours": 18.5,
        "tags": ["fastapi", "python", "rest-api", "pydantic", "sqlalchemy", "docker"],
        "image_url": "https://images.unsplash.com/photo-1558494949-ef010cbdcc31?w=400",
        "rating": 4.8,
        "enrollment_count": 78200,
    },
    {
        "title": "Generative AI with Stable Diffusion & ComfyUI",
        "description": "Create AI art, edit images, and build generative pipelines. Covers Stable Diffusion, ControlNet, IP-Adapter, LoRA training, and ComfyUI workflows.",
        "category": "Generative AI",
        "price": 17.99,
        "instructor": "Olivio Sarikas",
        "level": "Beginner",
        "duration_hours": 31.0,
        "tags": ["stable-diffusion", "generative-ai", "comfyui", "controlnet", "lora", "image-generation"],
        "image_url": "https://images.unsplash.com/photo-1547954575-855750c57bd3?w=400",
        "rating": 4.6,
        "enrollment_count": 62100,
    },
    {
        "title": "Data Engineering with dbt & Apache Airflow",
        "description": "Build robust ELT pipelines. Master dbt for transformations, Airflow for orchestration, and modern data stack patterns with Snowflake and BigQuery.",
        "category": "Data Engineering",
        "price": 20.99,
        "instructor": "Marc Lamberti",
        "level": "Intermediate",
        "duration_hours": 36.0,
        "tags": ["dbt", "airflow", "data-engineering", "etl", "snowflake", "bigquery"],
        "image_url": "https://images.unsplash.com/photo-1544383835-bda2bc66a55d?w=400",
        "rating": 4.7,
        "enrollment_count": 44600,
    },
    {
        "title": "Explainable AI: SHAP, LIME & Model Interpretability",
        "description": "Make your ML models transparent. Learn SHAP values, LIME, Integrated Gradients, and how to communicate model decisions to stakeholders.",
        "category": "Machine Learning",
        "price": 13.99,
        "instructor": "Christoph Molnar",
        "level": "Intermediate",
        "duration_hours": 17.0,
        "tags": ["explainable-ai", "shap", "lime", "model-interpretability", "machine-learning", "xai"],
        "image_url": "https://images.unsplash.com/photo-1509228468518-180dd4864904?w=400",
        "rating": 4.7,
        "enrollment_count": 29800,
    },
    {
        "title": "Speech Recognition & Audio AI with Whisper",
        "description": "Build speech-to-text pipelines, voice assistants, and audio classifiers. Covers OpenAI Whisper, Wav2Vec 2.0, speaker diarization, and real-time transcription.",
        "category": "NLP",
        "price": 14.99,
        "instructor": "Radford Alec",
        "level": "Intermediate",
        "duration_hours": 20.0,
        "tags": ["speech-recognition", "whisper", "audio-ai", "wav2vec", "voice-assistant", "nlp"],
        "image_url": "https://images.unsplash.com/photo-1478737270239-2f02b77fc618?w=400",
        "rating": 4.6,
        "enrollment_count": 23700,
    },
    {
        "title": "Causal Inference & A/B Testing for Data Scientists",
        "description": "Move beyond correlation to causation. Covers randomized experiments, observational studies, propensity score matching, diff-in-diff, and instrumental variables.",
        "category": "Statistics",
        "price": 15.99,
        "instructor": "Brady Neal",
        "level": "Advanced",
        "duration_hours": 22.0,
        "tags": ["causal-inference", "ab-testing", "statistics", "experimentation", "data-science"],
        "image_url": "https://images.unsplash.com/photo-1509228468518-180dd4864904?w=400",
        "rating": 4.8,
        "enrollment_count": 18400,
    },
    {
        "title": "AWS for Machine Learning Engineers",
        "description": "Deploy ML at scale on AWS. Covers SageMaker, Lambda, ECS, S3, ECR, Step Functions, and building serverless ML inference pipelines.",
        "category": "MLOps",
        "price": 22.99,
        "instructor": "Stephane Maarek",
        "level": "Intermediate",
        "duration_hours": 45.0,
        "tags": ["aws", "sagemaker", "cloud", "mlops", "serverless", "deployment"],
        "image_url": "https://images.unsplash.com/photo-1667372393119-3d4c48d07fc9?w=400",
        "rating": 4.7,
        "enrollment_count": 52300,
    },
    {
        "title": "Semantic Kernel & Microsoft Copilot Studio",
        "description": "Build enterprise AI solutions using Microsoft's Semantic Kernel framework. Covers plugins, planners, memory, and integration with Azure OpenAI.",
        "category": "Agentic AI",
        "price": 18.99,
        "instructor": "John Maeda",
        "level": "Intermediate",
        "duration_hours": 19.0,
        "tags": ["semantic-kernel", "microsoft", "azure-openai", "copilot", "agentic-ai", "enterprise-ai"],
        "image_url": "https://images.unsplash.com/photo-1677442135703-1787eea5ce01?w=400",
        "rating": 4.5,
        "enrollment_count": 16200,
    },
]


async def create_tables() -> None:
    """Create all tables if they don't exist."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables created/verified.")


async def seed_products(session: AsyncSession) -> None:
    """Insert seed products if the table is empty. Also writes to Qdrant."""
    from sqlalchemy import select, func as sqlfunc

    result = await session.execute(select(sqlfunc.count()).select_from(Product))
    count = result.scalar()
    if count and count > 0:
        logger.info(f"Products table already has {count} rows — skipping seed.")
        return

    logger.info("Seeding product catalog with %d courses...", len(SEED_PRODUCTS))
    products = []
    for item in SEED_PRODUCTS:
        product = Product(
            id=uuid.uuid4(),
            title=item["title"],
            description=item["description"],
            category=item["category"],
            price=item["price"],
            instructor=item["instructor"],
            level=item["level"],
            duration_hours=item["duration_hours"],
            tags=item["tags"],
            image_url=item["image_url"],
            rating=item["rating"],
            enrollment_count=item["enrollment_count"],
        )
        products.append(product)
        session.add(product)

    await session.commit()
    logger.info("Product catalog seeded successfully.")

    # Bootstrap Qdrant with the seeded products
    try:
        from app.products.vector import get_qdrant_service
        qdrant = await get_qdrant_service()
        await qdrant.ensure_collection()
        for product in products:
            await qdrant.upsert_product(product)
        logger.info("Qdrant collection bootstrapped with %d products.", len(products))
    except Exception as exc:
        logger.error("Qdrant bootstrap failed (will retry via sync_pending): %s", exc)
        # Mark all seeded products as sync_pending so the retry job picks them up
        for product in products:
            product.sync_pending = True
        await session.commit()


async def seed_admin(session: AsyncSession) -> None:
    """Create a default admin user if none exists."""
    from sqlalchemy import select

    result = await session.execute(select(User).where(User.role == UserRole.admin))
    existing = result.scalars().first()
    if existing:
        return

    admin = User(
        email="admin@smartreco.ai",
        hashed_password=pwd_context.hash("admin123"),
        full_name="SmartReco Admin",
        role=UserRole.admin,
    )
    session.add(admin)
    await session.commit()
    logger.info("Default admin created: admin@smartreco.ai / admin123")


async def init_db() -> None:
    """Full database initialisation sequence."""
    await create_tables()
    async with AsyncSessionLocal() as session:
        await seed_admin(session)
        await seed_products(session)
