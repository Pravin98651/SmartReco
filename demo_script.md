# SmartReco Demo Script

Follow this script exactly to showcase the project's differentiators and dynamic AI logic within a strict 3-minute hackathon presentation window.

## 0. Preparation (Before Presentation)
1. Ensure the platform is running (`npm run dev` + `uvicorn`).
2. Run the seed script: `python scripts/seed_demo_users.py`.
3. Keep two browser tabs open: one regular window, and one Incognito window.

## 1. The "Python Beginner" Persona (Tab 1)
- **Log in** as `python_demo@test.com` (pw: `demo123`).
- **Explain**: "This user has 3 days of browsing history. They looked at introductory Python courses and searched for basic tutorials."
- **Action**: Navigate to the **Recommendations** page.
- **Showcase**: 
  - Point out the **Narrative Text** at the top. It should explicitly reference their recent Python journey.
  - Show the courses: They should be heavily skewed towards Beginner/Python categories.
  - Explain the **Micro-animations**: Hover over the product cards to show the polished, glassmorphism UI.

## 2. The "MLOps Expert" Persona (Incognito Tab)
- **Log in** as `mlops_demo@test.com` (pw: `demo123`).
- **Explain**: "Now let's switch to a completely different persona. This user is an advanced engineer looking to productionize LLMs."
- **Action**: Navigate to the **Recommendations** page.
- **Showcase**:
  - Compare the **Narrative Text**. It will be completely different, referencing MLOps and advanced infrastructure.
  - Compare the courses: They should be Advanced-level, expensive, GenAI/MLOps courses.
- **Key Talking Point**: "The AI dynamically inferred their persona based on time-decayed event logs, not hardcoded forms."

## 3. The Admin Observability & Grounding (Tab 1)
- **Action**: Log out of the Python account, and log in as `admin@test.com`.
- **Action**: Go to the **Products / Qdrant Sync** tab.
- **Showcase**: 
  - The **Debug Metrics Panel**. Show that recommendations take exactly **2 LLM API Calls**, proving our efficiency claims.
  - The **Force Resync Button**. Click it to show how we handle vector database staleness dynamically in production.
- **Final Talking Point**: "Our AI is mathematically grounded. We have a CI gate that forces the LLM to only recommend actual product IDs from Qdrant, dropping hallucinations. You can see it all tracked in our LangSmith trace."

*End Demo*
