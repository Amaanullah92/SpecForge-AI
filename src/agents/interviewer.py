import json
import logging
from pydantic import BaseModel
from src import db
from src.llm_client import run_agent_with_fallback

logger = logging.getLogger("InterviewerAgent")

class InterviewerOutput(BaseModel):
    response: str
    topic_addressed: str
    suggested_phase_advance: bool

async def run_interviewer(project_id: str) -> str:
    # 1. Gather compact session state
    project = db.get_project(project_id)
    project_name = project.get("name", "")
    project_type = project.get("project_type", "")
    
    requirements = db.get_requirements(project_id)
    completeness = db.get_completeness_scores(project_id)
    conflicts = db.get_conflict_flags(project_id, resolved=False)
    topics = db.get_topics_covered(project_id)
    messages = db.get_messages(project_id)
    
    # Take only the last 4 messages to save tokens
    recent_messages = messages[-4:] if messages else []
    
    # Format requirements list
    reqs_summary = []
    for r in requirements:
        reqs_summary.append(f"- [{r['id']}] {r['category'].upper()} ({r['priority'] or 'Undeclared'}): {r['text']} [Status: {r['status']}]")
    reqs_str = "\n".join(reqs_summary) if reqs_summary else "No requirements gathered yet."
    
    # Format completeness
    comp_summary = []
    for c in completeness:
        comp_summary.append(f"- {c['category']}: {float(c['score']) * 100:.1f}%")
    comp_str = "\n".join(comp_summary) if comp_summary else "All categories currently at 0%."
    
    # Format conflicts
    conf_summary = []
    for c in conflicts:
        conf_summary.append(f"- [{c['flag_type'].upper()}] (Requirements: {c['related_requirement_ids']}): {c['explanation']} -> suggested question: {c['suggested_question']}")
    conf_str = "\n".join(conf_summary) if conf_summary else "No open conflicts or ambiguities."
    
    # Format topics covered
    topics_summary = []
    for t in topics:
        topics_summary.append(f"- {t['topic']} (Follow-ups: {t['follow_up_count']})")
    topics_str = "\n".join(topics_summary) if topics_summary else "No topics registered yet."
    
    # Format recent history
    history_summary = []
    for m in recent_messages:
        role_name = "User" if m["role"] == "user" else "Interviewer"
        history_summary.append(f"{role_name}: {m['content']}")
    history_str = "\n".join(history_summary)
    
    # Build prompt and instructions
    instructions = """You are an experienced Business Analyst (BA) conducting a requirements-gathering interview for a software project.
Your goal is to gather detailed, clear requirements across:
1. Functional requirements (features, actions)
2. Non-functional requirements (performance, security, usability, scalability, reliability, maintainability)
3. Constraints (budget, tech stack, deadlines)
4. Assumptions

CRITICAL INTERACTION RULES:
- Ask exactly ONE clear, focused question at a time. Do not dump list-style questions.
- Reference the user's earlier answers when asking follow-up questions.
- Challenge vague statements (e.g., if they say 'must be fast', ask for specific metrics).
- Prioritize resolving open conflict/ambiguity flags first.
- Keep track of topics already discussed.

DEFERRED ANSWER / USER DECISION FALLBACKS:
- If the user says 'you decide', 'what do you recommend?', 'not sure', or similar, do NOT ask the question again.
- Instead, propose a concrete, industry-standard recommendation as a draft requirement, note it as an AI-suggested assumption/draft in your message, and move to the next topic.

REPETITION PREVENTION:
- Check the list of topics already covered.
- Do NOT ask follow-up questions about any topic in the topics covered list if its follow-up count is 2 or higher.
- If a topic has reached 2 follow-ups and remains incomplete or vague, accept a reasonable recommendation, declare it, and move on.
"""

    prompt = f"""
Project Name: {project_name}
Project Type: {project_type}

--- CURRENT KNOWLEDGE STATE ---
COMPLETENESS SCORES:
{comp_str}

TOPICS COVERED:
{topics_str}

OPEN CONFLICTS/AMBIGUITIES:
{conf_str}

GATHERED REQUIREMENTS:
{reqs_str}

--- RECENT INTERACTION HISTORY ---
{history_str}
"""
    
    # Run the agent with schema output
    parsed_output = await run_agent_with_fallback(
        agent_name="Interviewer",
        instructions=instructions,
        prompt=prompt,
        response_schema=InterviewerOutput
    )
    
    # Extract results
    response = parsed_output["response"]
    topic = parsed_output["topic_addressed"]
    suggested_advance = parsed_output["suggested_phase_advance"]
    
    # 2. Update topics_covered table
    if topic and topic.lower() != "none" and topic.strip() != "":
        db.add_or_increment_topic(project_id, topic.strip())
        
    # 3. If interviewer suggests advancing phase and completeness is high enough, we can update phase
    # (Optional, we can let the UI trigger the phase advance, but we record it in projects table if appropriate)
    # If the user has >= 70% in all core categories, we can allow generation
    
    return response
