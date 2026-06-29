import asyncio
import logging
from src import db

logger = logging.getLogger("Orchestrator")

async def run_chat_turn(project_id: str, user_message: str) -> str:
    # 1. Save user message to database
    db.add_message(project_id, "user", user_message)
    
    # Fetch project details
    project = db.get_project(project_id)
    phase = project.get("phase", "intake")
    
    # If in intake, advance phase to interview
    if phase == "intake":
        db.update_project_phase(project_id, "interview")
        phase = "interview"
        
    # Import agents here to avoid circular dependencies
    from src.agents.interviewer import run_interviewer
    from src.agents.classifier import run_chat_extractor_and_classifier
    from src.agents.conflict import run_conflict_detector
    
    # 2. Extract and classify requirements from the new conversation state
    # This step reads the message history and updates the requirements in Supabase
    try:
        await run_chat_extractor_and_classifier(project_id)
    except Exception as e:
        logger.error(f"Error in chat extraction/classification: {str(e)}")
        
    # 3. Detect conflicts/ambiguities based on the updated requirements set
    try:
        await run_conflict_detector(project_id)
    except Exception as e:
        logger.error(f"Error in conflict detection: {str(e)}")
        
    # 4. Run the interviewer to generate the next response
    response_text = await run_interviewer(project_id)
    
    # 5. Save agent response to database
    db.add_message(project_id, "interviewer_agent", response_text)
    
    return response_text

async def run_document_extraction(project_id: str, doc_id: str, file_text: str):
    from src.agents.extractor import run_document_extractor
    from src.agents.conflict import run_conflict_detector
    from src.agents.classifier import run_chat_extractor_and_classifier
    
    # Update project phase to extraction
    db.update_project_phase(project_id, "extraction")
    
    # 1. Extract candidate requirements from the text
    try:
        await run_document_extractor(project_id, doc_id, file_text)
        db.mark_document_extracted(doc_id)
    except Exception as e:
        logger.error(f"Error in document extraction: {str(e)}")
        db.update_project_phase(project_id, "interview")
        raise e
        
    # 2. Re-run classifier and conflict detector
    try:
        await run_chat_extractor_and_classifier(project_id)
        await run_conflict_detector(project_id)
    except Exception as e:
        logger.error(f"Error in post-extraction classification/conflict check: {str(e)}")
        
    # Move phase back to interview so the interviewer can address any gaps/conflicts from the doc
    db.update_project_phase(project_id, "interview")

async def generate_srs(project_id: str) -> str:
    from src.agents.generator import run_srs_generator
    
    db.update_project_phase(project_id, "generation")
    try:
        srs_content = await run_srs_generator(project_id)
        db.update_project_phase(project_id, "review")
        return srs_content
    except Exception as e:
        logger.error(f"Error in SRS generation: {str(e)}")
        db.update_project_phase(project_id, "interview")
        raise e
