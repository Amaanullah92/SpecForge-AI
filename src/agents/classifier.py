import logging
from pydantic import BaseModel, Field
from src import db
from src.llm_client import run_agent_with_fallback

logger = logging.getLogger("ClassifierAgent")

class CategoryScore(BaseModel):
    category: str = Field(description="The category: functional, non_functional, constraint, assumption, or non-functional subcategories (performance, security, usability, scalability, reliability, maintainability).")
    score: float = Field(description="Completeness score for this category, between 0.0 (no requirements gathered) and 1.0 (fully complete).")

class ClassifiedRequirement(BaseModel):
    id: str = Field(default="", description="The UUID of the requirement if it is an existing one being updated. Leave empty if this is a newly discovered requirement.")
    text: str = Field(description="Refined requirement statement. Keep text clear and active.")
    category: str = Field(description="Category: functional, non_functional, constraint, or assumption.")
    subcategory: str = Field(default="", description="If non_functional, specify: performance, security, usability, scalability, reliability, maintainability. Otherwise leave empty.")
    priority: str = Field(description="MoSCoW priority: must, should, could, or wont.")
    status: str = Field(description="Status: draft, clarified, confirmed, conflicted.")
    source_excerpt: str = Field(default="", description="The text from the conversation transcript or details that sourced this requirement.")

class ClassifierResult(BaseModel):
    requirements: list[ClassifiedRequirement]
    completeness_scores: list[CategoryScore]

async def run_chat_extractor_and_classifier(project_id: str):
    # 1. Fetch current requirements and chat messages
    requirements = db.get_requirements(project_id)
    messages = db.get_messages(project_id)
    
    # Format existing requirements
    reqs_list = []
    for r in requirements:
        reqs_list.append(f"- ID: {r['id']} | Category: {r['category']} | Subcategory: {r['subcategory'] or 'None'} | Priority: {r['priority'] or 'None'} | Status: {r['status']}\n  Text: {r['text']}")
    reqs_str = "\n\n".join(reqs_list) if reqs_list else "No requirements gathered yet."
    
    # Format messages
    transcript_list = []
    for idx, m in enumerate(messages):
        transcript_list.append(f"[{idx}] {m['role'].upper()}: {m['content']}")
    transcript_str = "\n".join(transcript_list) if transcript_list else "No chat history yet."
    
    instructions = """You are a Requirements Classifier and Completeness Analyst.
Your job is to read the conversation transcript and the current list of requirements, and perform two tasks:

TASK 1: Extract & Classify Requirements
- Identify new requirements discussed in the chat transcript.
- Update the category, subcategory, priority (MoSCoW), status (draft, clarified, confirmed, conflicted), and text of existing requirements.
- Match existing requirements to their original ID.
- Keep requirement statements precise, active, and testable.
- Tag any requirement that has been agreed upon as 'confirmed' or 'clarified'. Tag unresolved ones or those with new doubts as 'conflicted' or 'draft'.

TASK 2: Update Completeness Scores
- Calculate a completeness score (from 0.0 to 1.0) for each core category: functional, non_functional, constraint, assumption.
- Calculate completeness scores for each non-functional subcategory: performance, security, usability, scalability, reliability, maintainability.
- Base these scores on whether the details gathered are sufficient to write a professional SRS (e.g., if there are no security requirements, security score = 0.0. If security requirements are highly detailed, security score = 1.0).
"""

    prompt = f"""
--- CURRENT REQUIREMENTS ---
{reqs_str}

--- CHAT TRANSCRIPT ---
{transcript_str}
"""

    parsed_result = await run_agent_with_fallback(
        agent_name="Classifier",
        instructions=instructions,
        prompt=prompt,
        response_schema=ClassifierResult
    )
    
    classified_reqs = parsed_result.get("requirements", [])
    scores = parsed_result.get("completeness_scores", [])
    
    # Track existing requirement IDs
    existing_ids = {r["id"] for r in requirements}
    
    # Get last user message ID to use as a source ref if needed
    last_user_msg_id = None
    for m in reversed(messages):
        if m["role"] == "user":
            last_user_msg_id = m["id"]
            break
            
    # Process requirements updates/inserts
    for req in classified_reqs:
        req_id = req.get("id", "")
        
        # Determine category and priority (coalescing empty strings to None)
        category = req["category"].lower().strip()
        subcategory = req["subcategory"].lower().strip() if req["subcategory"] else None
        priority = req["priority"].lower().strip() if req["priority"] else None
        status = req["status"].lower().strip() or "draft"
        
        if req_id and req_id in existing_ids:
            # Update existing
            db.update_requirement(req_id, {
                "text": req["text"],
                "category": category,
                "subcategory": subcategory,
                "priority": priority,
                "status": status,
                "version": 1  # Standard default versioning for now
            })
        else:
            # Insert new
            new_req = db.add_requirement(
                project_id=project_id,
                text=req["text"],
                category=category,
                subcategory=subcategory,
                priority=priority,
                status=status
            )
            # Add source reference back to the user message
            if new_req and last_user_msg_id and req.get("source_excerpt"):
                db.add_source_ref(
                    requirement_id=new_req["id"],
                    source_type="chat",
                    ref_id=last_user_msg_id,
                    excerpt=req["source_excerpt"]
                )
                
    # Update completeness scores in database
    for score in scores:
        cat_name = score["category"].lower().strip()
        cat_score = min(max(float(score["score"]), 0.0), 1.0)
        db.update_completeness_score(project_id, cat_name, cat_score)
        
    logger.info(f"Classification and completeness score updating complete for project {project_id}")
