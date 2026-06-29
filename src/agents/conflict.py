import logging
from pydantic import BaseModel, Field
from src import db
from src.llm_client import run_agent_with_fallback

logger = logging.getLogger("ConflictDetector")

class ConflictFlagModel(BaseModel):
    flag_type: str = Field(description="The type of issue: 'ambiguous', 'contradiction', or 'gap'.")
    related_requirement_ids: list[str] = Field(default=[], description="List of requirement UUIDs involved (leave empty for general gaps).")
    explanation: str = Field(description="Description of why this represents a conflict, ambiguity, or gap.")
    suggested_question: str = Field(description="A targeted clarifying question for the Interviewer agent to ask the user.")

class ConflictDetectorResult(BaseModel):
    flags: list[ConflictFlagModel]

async def run_conflict_detector(project_id: str):
    # 1. Fetch current requirements
    requirements = db.get_requirements(project_id)
    if not requirements:
        return
        
    # Format requirements for prompt
    reqs_list = []
    for r in requirements:
        reqs_list.append(f"- ID: {r['id']} | Category: {r['category']} | Status: {r['status']}\n  Text: {r['text']}")
    reqs_str = "\n\n".join(reqs_list)
    
    instructions = """You are a Quality Assurance and Business Analyst Agent.
Your job is to read a list of requirements for a software project and detect:
1. Contradictions: requirements that directly oppose or contradict each other (e.g., 'must run offline' vs 'must sync in real-time').
2. Ambiguities: requirements that are vague, subjective, or lack measurable detail (e.g., 'the system should be fast', 'modern UI').
3. Gaps: critical missing areas of the system based on the current requirements (e.g., no mention of user login in a multi-role dashboard system).

For each issue, return a flag object with type, related requirement IDs, explanation, and a suggested clarifying question.
"""

    prompt = f"""
Analyze the following list of requirements for issues:

--- BEGIN REQUIREMENTS LIST ---
{reqs_str}
--- END REQUIREMENTS LIST ---
"""

    parsed_result = await run_agent_with_fallback(
        agent_name="ConflictDetector",
        instructions=instructions,
        prompt=prompt,
        response_schema=ConflictDetectorResult
    )
    
    detected_flags = parsed_result.get("flags", [])
    
    # Mark old flags as resolved
    try:
        db.supabase.table("conflict_flags").update({"resolved": True}).eq("project_id", project_id).execute()
    except Exception as e:
        logger.error(f"Failed to clear old conflict flags: {str(e)}")
        
    # Insert new flags
    for flag in detected_flags:
        # Validate IDs exist in our requirement set
        valid_ids = [r["id"] for r in requirements]
        related_ids = [rid for rid in flag["related_requirement_ids"] if rid in valid_ids]
        
        db.add_conflict_flag(
            project_id=project_id,
            flag_type=flag["flag_type"],
            related_requirement_ids=related_ids,
            explanation=flag["explanation"],
            suggested_question=flag["suggested_question"]
        )
        
        # Optionally, we can mark the related requirements as 'conflicted' in status
        for rid in related_ids:
            db.update_requirement(rid, {"status": "conflicted"})
            
    logger.info(f"Conflict detection complete. Logged {len(detected_flags)} issues.")
